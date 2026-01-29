from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from dbPG import init_db, upsert_file, fetch_next_batch, mark_done, mark_failed, store_facts
from tree_sitter_languages import get_parser
import re
from os import getenv
from dotenv import load_dotenv
import requests
import uuid

load_dotenv()
github_mcp_params = StreamableHTTPConnectionParams(
    url=getenv("GITHUB_MCP_URL"),
    headers={"Authorization": "Bearer " + getenv("GITHUB_PAT_API_KEY")}
)

github_mcp_client = McpToolset(connection_params=github_mcp_params)

def request_default_branch(owner: str, repo: str,):
    token = getenv("GITHUB_PAT_API_KEY")
    url = f"https://api.github.com/repos/{owner}/{repo}"
    resp = requests.get(url, headers={"Authorization": f"Bearer {token}"})
    resp.raise_for_status()
    return resp.json()["default_branch"]

def request_tree(owner: str, repo: str, ref: str):
    token = getenv("GITHUB_PAT_API_KEY")
    tree_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{ref}?recursive=1"
    tree_resp = requests.get(tree_url, headers={"Authorization": f"Bearer {token}"})
    tree_resp.raise_for_status()
    return tree_resp.json()

def get_repo_tree(owner: str, repo: str, ref: str = "main"):
    """
    Returns:
    [
      { "path": "src/A.cs", "sha": "abc123" }
    ]
    """
    tree = request_tree(owner, repo, ref)

    files = []
    for item in tree["tree"]:
        if item["type"] == "blob":  # file
            files.append({
                "path": item["path"],
                "sha": item["sha"]
            })

    return files

def parse_csharp_ast(
    owner: str,
    repo: str,
    commit_sha: str,
    path: str,
    content: str,
    file_type: str = "source"  # could be "test" or "config" too
) -> dict:
    """
    Parse a C# source file and extract detailed AST-based facts.
    
    Returns a dictionary suitable for storing in Postgres.
    """
    
    parser = get_parser("c_sharp")
    tree = parser.parse(bytes(content, "utf-8"))
    root = tree.root_node

    # Top-level file info
    facts = {
        "owner": owner,
        "repo": repo,
        "commit_sha": commit_sha,
        "file_path": path,
        "language": "csharp",
        "file_type": file_type,
        "namespace": None,
        "loc": len(content.splitlines()),
        "imports": set(),
        "types": [],
        "methods": [],
        "type_usage": set()    # used types
    }

    # Helper to extract namespace
    for node in root.children:
        if node.type == "namespace_declaration":
            name_node = node.child_by_field_name("name")
            if name_node:
                facts["namespace"] = name_node.text.decode()

    # Walk AST recursively
    def walk(node, parent_type=None):
        # Imports
        if node.type == "using_directive":
            name_node = node.child_by_field_name("name")
            if name_node:
                facts["imports"].add(name_node.text.decode())

        # Types (class, interface, struct, enum)
        if node.type in (
            "class_declaration",
            "interface_declaration",
            "struct_declaration",
            "enum_declaration",
        ):
            type_name_node = node.child_by_field_name("name")
            type_name = type_name_node.text.decode("utf-8") if type_name_node else None

            base_types = []

            for child in node.children:
                if child.type == "base_list":
                    for base in child.children:
                        if base.type in (
                            "identifier",
                            "qualified_name",
                            "generic_name",
                        ):
                            base_types.append(base.text.decode("utf-8"))

            extends = None
            implements = []

            if node.type == "class_declaration":
                if base_types:
                    extends = base_types[0]
                    implements = base_types[1:]
            elif node.type == "interface_declaration":
                implements = base_types

            facts["types"].append({
                "type_name": type_name,
                "type_kind": node.type.replace("_declaration", ""),
                "base_types": base_types,
                "extends": extends,
                "implements": implements,
            })

        # Methods
        if node.type == "method_declaration":
            name_node = node.child_by_field_name("name")
            method_name = name_node.text.decode() if name_node else None

            return_type_node = node.child_by_field_name("type")
            return_type = return_type_node.text.decode() if return_type_node else None

            params = []

            for child in node.children:
                if child.type == "parameter_list":
                    for param_node in child.children:
                        if param_node.type != "parameter":
                            continue

                        param_type_node = param_node.child_by_field_name("type")
                        param_name_node = param_node.child_by_field_name("name")

                        if not param_type_node or not param_name_node:
                            continue

                        params.append({
                            "type": param_type_node.text.decode("utf-8"),
                            "name": param_name_node.text.decode("utf-8"),
                        })

            # Optional: detect async
            is_async = any(c.type == "async_modifier" for c in node.children)

            facts["methods"].append({
                "method_name": method_name,
                "declaring_type": parent_type,
                "parameters": params,
                "return_type": return_type,
                "is_async": is_async,
            })

        # Track type usage in parameters, return types, and variable declarations
        if node.type in ["variable_declarator", "parameter"]:
            type_node = node.child_by_field_name("type")
            if type_node:
                facts["type_usage"].add(type_node.text.decode())

        if node.type == "method_declaration":
            return_type_node = node.child_by_field_name("type")
            if return_type_node:
                facts["type_usage"].add(return_type_node.text.decode())

        # Recursive walk
        for child in node.children:
            child_name_node = node.child_by_field_name("name")
            child_type_name = child_name_node.text.decode() if child_name_node else parent_type
            walk(child, parent_type=child_type_name)

    walk(root)

    facts["imports"] = list(facts["imports"])
    facts["type_usage"] = list(facts["type_usage"])

    return facts

def decode_file(content: str, encoding: str = "utf-8") -> str:
    if encoding == "base64":
        import base64
        return base64.b64decode(content).decode("utf-8")
    return content

def request_content(owner, repo, path, ref="main"):
    token = getenv("GITHUB_PAT_API_KEY")

    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {token}"},
        params={"ref": ref}
    )
    resp.raise_for_status()

    return resp.json()

def parse_file(owner: str, repo: str, path: str, commit_sha: str, ref: str = "main"):
    # Fetch file content
    response = request_content(owner=owner, repo=repo, path=path, ref=ref)
    content = decode_file(response["content"], response.get("encoding", "utf-8"))

    # Parse AST
    return parse_csharp_ast(owner, repo, commit_sha, path, content)

def main():
    # owner = "halilozel1903"
    # repo = "CSharpExamples"

    owner = "dotnetcore"
    repo = "CAP"

    init_db()

    default_branch = request_default_branch(owner, repo)

    # 1️⃣ Ingest repo tree
    print(f"Getting Repo Tree {owner}/{repo}")
    for file in get_repo_tree(owner, repo, default_branch):
        if file["path"].endswith(".cs"):
            upsert_file(f"{owner}/{repo}", file["path"], file["sha"])

    # 2️⃣ Batch loop
    while True:
        batch = fetch_next_batch(f"{owner}/{repo}", limit=5)
        if not batch:
            print(f"Repo {owner}/{repo} fully parsed ✅")
            break
        print("Batch:")
        for file_id, path, sha in batch:
            try:
                parsed = parse_file(owner, repo, path, sha, default_branch)
                import json
                print(f"\n=== Parsed file: {path} ===")
                print(json.dumps(parsed, indent=2))
                # TODO: store facts in PostgreSQL
                store_facts(parsed)
                # TODO: store embeddings in Qdrant
                mark_done(file_id)
            except Exception as e:
                mark_failed(file_id, str(e))

if __name__ == "__main__":
    main()
