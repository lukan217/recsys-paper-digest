/* Run in functions.exec with `tools` and call publishConnectorPlan(config).
 * config = { repository: "owner/repo", branch: "main", workspace: "/absolute/repo",
 *   planPath: "/absolute/plan.json", python: "/absolute/python",
 *   publicationScript: "/absolute/skill/scripts/publication.py",
 *   environment: { PYTHONPATH: "...", DIGEST_NODE_MODULES: "..." } }
 * Generate the plan with publication.py first. After artifacts, generate a state
 * plan from a fresh exact remote snapshot and call this same function again.
 */
async function publishConnectorPlan(config) {
  const quote = value => "'" + String(value).replace(/'/g, "'\\''") + "'";
  const environment = Object.entries(config.environment || {}).map(([key, value]) => `${key}=${value}`);
  async function python(...args) {
    const result = await tools.exec_command({
      cmd: ["env", ...environment, config.python, ...args].map(quote).join(" "),
      max_output_tokens: 24000,
      yield_time_ms: 10000,
    });
    if (result.exit_code !== 0) throw new Error(`Publication command failed: ${result.output}`);
    return result.output;
  }
  // Each response is independently JSON decoded, so a truncated tool response
  // stops execution instead of silently publishing shortened image bytes.
  async function readPlan(path) {
    const size = Number(await python("-c", "from pathlib import Path; import sys; print(len(Path(sys.argv[1]).read_text()))", path));
    let source = "";
    for (let start = 0; start < size; start += 16384) {
      const chunk = await python("-c", "from pathlib import Path; import json,sys; text=Path(sys.argv[1]).read_text(); start=int(sys.argv[2]); print(json.dumps(text[start:start+16384]))", path, String(start));
      source += JSON.parse(chunk);
    }
    return JSON.parse(source);
  }
  async function writeTree(path, tree) {
    const source = JSON.stringify(tree);
    for (let start = 0; start < source.length; start += 16384) {
      await python("-c", "from pathlib import Path; import sys; p=Path(sys.argv[1]); p.parent.mkdir(parents=True,exist_ok=True); f=p.open(sys.argv[3],encoding='utf-8'); f.write(sys.argv[2]); f.close()", path, source.slice(start, start + 16384), start ? "a" : "w");
    }
  }
  function succeeded(result) {
    if (result.isError) throw new Error(JSON.stringify(result.content));
    return result.structuredContent;
  }
  const api = `https://api.github.com/repos/${config.repository}`;
  async function fetch(path) {
    const result = await tools.mcp__codex_apps__github_fetch({ url: `${api}/${path}` });
    return JSON.parse(succeeded(result).content);
  }

  const plan = await readPlan(config.planPath);
  const head = await fetch(`git/ref/heads/${config.branch}`);
  if (head.object.sha !== plan.base_commit) throw new Error("Branch advanced after plan; recreate the plan from its new exact state.");
  const elements = [];
  for (const file of plan.files) {
    const result = await tools.mcp__codex_apps__github_create_blob({
      repository_full_name: config.repository, content: file.content, encoding: "base64",
    });
    const sha = succeeded(result).sha;
    if (sha !== file.sha) throw new Error(`Uploaded bytes differ: ${file.path}`);
    elements.push({ path: file.path, mode: "100644", type: "blob", sha });
  }
  const createdTree = succeeded(await tools.mcp__codex_apps__github_create_tree({
    repository_full_name: config.repository, base_tree_sha: plan.base_tree, tree_elements: elements,
  })).sha;
  let commit = plan.base_commit;
  if (createdTree !== plan.base_tree) {
    commit = succeeded(await tools.mcp__codex_apps__github_create_commit({
      repository_full_name: config.repository, parent_sha: plan.base_commit,
      tree_sha: createdTree, message: plan.message,
    })).sha;
    succeeded(await tools.mcp__codex_apps__github_update_ref({
      repository_full_name: config.repository, branch_name: config.branch, sha: commit, force: false,
    }));
  }
  const published = await fetch(`git/commits/${commit}`);
  if (published.sha !== commit || published.tree.sha !== createdTree) throw new Error("Exact commit readback differs from the submitted tree.");
  const tree = await fetch(`git/trees/${published.tree.sha}?recursive=1`);
  tree.commit_sha = commit;
  const treePath = `${config.workspace}/runtime/publication-readback-${plan.phase}.json`;
  await writeTree(treePath, tree);
  const result = await python(config.publicationScript, "--workspace", config.workspace,
    "verify", "--plan", config.planPath, "--remote-tree", treePath, "--commit", commit);
  return JSON.parse(result);
}
