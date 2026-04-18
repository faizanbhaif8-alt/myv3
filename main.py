import os
import json
import subprocess
import shutil
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import git
from git import Repo
import requests
import openai
from pathlib import Path

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)

# -------------------------------
# Secure Config from Replit Secrets
# -------------------------------
DEEPSEEK_OFFICIAL_KEY = os.environ.get("DEEPSEEK_API_KEY")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_USERNAME = os.environ.get("GITHUB_USERNAME")

if not GITHUB_TOKEN or not GITHUB_USERNAME:
    raise Exception("Missing GitHub secrets. Set GITHUB_TOKEN and GITHUB_USERNAME in Replit Secrets.")

# -------------------------------
# AI Client with Fallback
# -------------------------------
class DeepSeekAIBot:
    def __init__(self):
        self.use_official = bool(DEEPSEEK_OFFICIAL_KEY)
        self.official_key = DEEPSEEK_OFFICIAL_KEY
        self.openrouter_key = OPENROUTER_KEY

    def generate(self, prompt):
        # Try official DeepSeek API first
        if self.use_official and self.official_key:
            try:
                headers = {
                    "Authorization": f"Bearer {self.official_key}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7
                }
                response = requests.post(
                    "https://api.deepseek.com/v1/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=30
                )
                if response.status_code == 200:
                    return response.json()["choices"][0]["message"]["content"]
                else:
                    print(f"Official API failed: {response.text}")
            except Exception as e:
                print(f"Official API error: {e}")

        # Fallback to OpenRouter (DeepSeek V3)
        if self.openrouter_key:
            try:
                headers = {
                    "Authorization": f"Bearer {self.openrouter_key}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "deepseek/deepseek-v3-base",
                    "messages": [{"role": "user", "content": prompt}]
                }
                response = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=30
                )
                if response.status_code == 200:
                    return response.json()["choices"][0]["message"]["content"]
                else:
                    print(f"OpenRouter failed: {response.text}")
            except Exception as e:
                print(f"OpenRouter error: {e}")

        return "AI service unavailable. Please check API keys."

ai_bot = DeepSeekAIBot()

# -------------------------------
# GitHub Helper Functions
# -------------------------------
def create_github_repo(repo_name):
    """Create a new GitHub repo using the API."""
    url = "https://api.github.com/user/repos"
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    data = {"name": repo_name, "private": False}
    response = requests.post(url, headers=headers, json=data)
    if response.status_code == 201:
        return response.json()["clone_url"]
    else:
        raise Exception(f"Repo creation failed: {response.text}")

def push_to_github(local_path, repo_name, commit_message="AI generated project"):
    """Initialize git, commit, and push to GitHub."""
    repo_url = f"https://{GITHUB_TOKEN}@github.com/{GITHUB_USERNAME}/{repo_name}.git"
    try:
        if os.path.exists(os.path.join(local_path, ".git")):
            repo = Repo(local_path)
        else:
            repo = Repo.init(local_path)

        # Add all files
        repo.git.add(A=True)
        # Commit
        if repo.is_dirty(untracked_files=True):
            repo.index.commit(commit_message)
        # Set remote
        try:
            origin = repo.remote("origin")
            origin.set_url(repo_url)
        except ValueError:
            origin = repo.create_remote("origin", repo_url)

        # Push
        origin.push(refspec="HEAD:main", force=True)
        return f"https://github.com/{GITHUB_USERNAME}/{repo_name}"
    except Exception as e:
        raise Exception(f"Git push error: {e}")

def write_project_files(base_path, project_structure):
    """
    Expects project_structure as dict: { "filepath": "content", ... }
    """
    for file_path, content in project_structure.items():
        full_path = os.path.join(base_path, file_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)

# -------------------------------
# AI Command Parsing & Execution
# -------------------------------
def parse_and_build_project(command_text):
    """Ask AI to generate file structure based on user command."""
    prompt = f"""
You are an AI that generates full project code based on user requests.
User command: "{command_text}"

Generate a JSON object with keys as file paths (relative to project root) and values as file contents.
Include all necessary files (e.g., index.html, style.css, script.js, README.md, requirements.txt if Python).
Only output valid JSON. No extra text.
Example format:
{{
  "index.html": "<html>...</html>",
  "style.css": "body{{...}}",
  "app.py": "print('hello')"
}}
"""
    ai_response = ai_bot.generate(prompt)
    # Try to extract JSON
    try:
        # Find first { and last }
        start = ai_response.find('{')
        end = ai_response.rfind('}') + 1
        if start == -1 or end == 0:
            raise ValueError("No JSON found")
        json_str = ai_response[start:end]
        project_files = json.loads(json_str)
        return project_files
    except Exception as e:
        print(f"AI parsing error: {e}\nResponse: {ai_response}")
        return None

# -------------------------------
# Flask Routes
# -------------------------------
@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.json
    user_message = data.get('message', '').strip()
    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    # Check if it's a project creation command
    if user_message.lower().startswith(("create project", "new project", "build", "generate")):
        # Step 1: Generate files via AI
        project_files = parse_and_build_project(user_message)
        if not project_files:
            return jsonify({"response": "Failed to parse AI response. Please rephrase your project request."})

        # Step 2: Create temp directory
        project_name = user_message[:20].replace(" ", "_")
        temp_dir = f"/tmp/{project_name}"
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        os.makedirs(temp_dir)

        # Step 3: Write files
        write_project_files(temp_dir, project_files)

        # Step 4: Create GitHub repo and push
        try:
            repo_url = create_github_repo(project_name)
            github_link = push_to_github(temp_dir, project_name, f"AI: {user_message[:50]}")
            # Cleanup
            shutil.rmtree(temp_dir)
            return jsonify({
                "response": f"✅ Project created successfully!\n\n📁 Repo: {github_link}\n\nFiles generated:\n" + "\n".join(project_files.keys())
            })
        except Exception as e:
            return jsonify({"response": f"❌ GitHub error: {str(e)}"}), 500
    else:
        # Regular AI chat
        ai_reply = ai_bot.generate(user_message)
        return jsonify({"response": ai_reply})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)