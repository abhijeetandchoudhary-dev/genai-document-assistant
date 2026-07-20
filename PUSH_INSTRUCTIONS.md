# Push instructions

Rename the existing `datascience` repository to `genai-document-assistant` in GitHub first:

**Repository → Settings → General → Repository name**

Then run these commands from inside this folder:

```bash
git init
git branch -M main
git remote add origin https://github.com/govardhanreddi/genai-document-assistant.git
git add .
git commit -m "Rebuild GenAI document assistant"
git push -u origin main --force-with-lease
```

This clean package intentionally excludes the previously committed `venv` and `__pycache__` directories. Download a backup before rewriting the branch.
