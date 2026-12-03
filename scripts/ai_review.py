import os
import subprocess
import requests

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
REPO = os.environ["REPO"]
PR_NUMBER = os.environ["PR_NUMBER"]
BASE_SHA = os.environ["BASE_SHA"]
HEAD_SHA = os.environ["HEAD_SHA"]

MAX_DIFF_CHARS = 15000  # limite de custo/tamanho, decisao deliberada
AGENT_CONFIG_PATH = "agents/pr-reviewer"


def load_system_prompt() -> str:
    parts = []
    for filename in ["AGENT.md", "SKILLS.md", "LIMITATIONS.md"]:
        with open(f"{AGENT_CONFIG_PATH}/{filename}", encoding="utf-8") as f:
            parts.append(f.read())
    return "\n\n---\n\n".join(parts)


def get_diff() -> str:
    result = subprocess.run(
        ["git", "diff", f"{BASE_SHA}...{HEAD_SHA}"],
        capture_output=True, text=True, check=True
    )
    diff = result.stdout
    if len(diff) > MAX_DIFF_CHARS:
        diff = diff[:MAX_DIFF_CHARS] + "\n\n[diff truncado por limite de tamanho]"
    return diff


def call_gemini(diff: str, system_prompt: str) -> str:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-3.5-flash:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": f"Diff a analisar:\n\n{diff}"}]}],
    }
    response = requests.post(url, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


def post_comment(body: str):
    url = f"https://api.github.com/repos/{REPO}/issues/{PR_NUMBER}/comments"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    full_body = (
        f"### Revisao automatizada (Gemini)\n\n{body}\n\n"
        "*Este comentario e gerado por IA e e apenas informativo. "
        "Nao substitui SAST, SCA, ou revisao humana.*"
    )
    response = requests.post(url, headers=headers, json={"body": full_body}, timeout=30)
    response.raise_for_status()


if __name__ == "__main__":
    diff_content = get_diff()
    if not diff_content.strip():
        print("Diff vazio, nada a rever.")
    else:
        system_prompt = load_system_prompt()
        review = call_gemini(diff_content, system_prompt)
        post_comment(review)
        print("Comentario publicado com sucesso.")