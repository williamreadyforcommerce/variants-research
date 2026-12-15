"""Cliente de Codex CLI. Solo usa la sesión local de ChatGPT, sin claves API."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .catalog import digest
from .policy import load_rules
from .review import PROMPT, SCHEMA
from .telemetry import event


def codex_binary():
    """Resuelve el binario nativo, también cuando la app no modifica PATH."""
    explicit = os.environ.get("VARIANTS_CODEX_BIN")
    candidates = [explicit] if explicit else [shutil.which("codex")]
    if not explicit and os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", ""))
        candidates.append(str(base / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"))
        # Instalación npm: ejecutar el binario nativo, nunca un .cmd mediante shell.
        npm = Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai"
        for pattern in ("codex/vendor/*/codex/codex.exe",
                        "codex/node_modules/@openai/codex-*/vendor/*/codex/codex.exe",
                        "codex-*/vendor/*/codex/codex.exe"):
            candidates.extend(str(p) for p in sorted(npm.glob(pattern)))
    for candidate in candidates:
        if candidate and Path(candidate).suffix.lower() not in (".cmd", ".bat", ".ps1"):
            if Path(candidate).is_file():
                return str(Path(candidate).resolve())
    raise RuntimeError("No se encontró Codex CLI nativo. Instale Codex o defina VARIANTS_CODEX_BIN.")


class CodexUnavailable(RuntimeError):
    """Codex no puede atender consultas (cuota, sesión o instalación); no dice nada del producto."""


class Codex:
    """Solo admite la sesión local de ChatGPT. La demo predeterminada es independiente."""

    def __init__(self):
        self.binary = codex_binary()
        self.env = {k: v for k, v in os.environ.items()
                    if k.upper() not in {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL",
                                         "CODEX_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID",
                                         "CODEX_ACCESS_TOKEN"}}
        auth = self.run(["login", "status"], timeout=20)
        if "logged in using chatgpt" not in (auth.stdout + auth.stderr).lower():
            raise RuntimeError("Se necesita la sesión de ChatGPT. No se activará otra vía.")
        self.version = digest([self.run(["--version"]).stdout, PROMPT, SCHEMA])

    def run(self, args, *, data="", cwd=None, timeout=120):
        try:
            result = subprocess.run([self.binary, *args], input=data, capture_output=True,
                                    encoding="utf-8", errors="replace", env=self.env, cwd=cwd,
                                    timeout=timeout, shell=False, check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("No se completó la llamada de consola. Revisar sesión o tiempo.") from exc
        except OSError as exc:
            raise CodexUnavailable("No se pudo iniciar Codex CLI. Revisar su instalación.") from exc
        if result.returncode:
            raise CodexUnavailable("Codex CLI no completó la consulta. Comprobar sesión, versión y cuota.")
        return result

    def request(self, prompt, schema_def, *, search=False):
        with event("ai_request", search=search):
            return self._request(prompt, schema_def, search=search)

    def _request(self, prompt, schema_def, *, search=False):
        # El contenido de la página va por stdin. Ninguna cadena del modelo es un argumento.
        with tempfile.TemporaryDirectory() as folder:
            schema = Path(folder) / "schema.json"
            schema.write_text(json.dumps(schema_def), encoding="utf-8")
            args = ["-a", "never", "exec", "--ephemeral", "--ignore-user-config",
                    "--sandbox", "read-only", "--skip-git-repo-check", "--disable", "shell_tool",
                    "--disable", "apps", "--disable", "plugins", "--disable", "multi_agent",
                    "-c", "web_search=live" if search else "web_search=disabled",
                    "--output-schema", str(schema), "-"]
            result = self.run(args, cwd=folder, data=prompt, timeout=180 if search else 120)
            try:
                return json.loads(result.stdout)
            except json.JSONDecodeError:
                return None

    def __call__(self, context):
        data = dict(context)
        rules = data.pop("rules", None) or load_rules()
        prompt = (PROMPT + "\nREGLAS\n" + json.dumps(rules, ensure_ascii=False)
                  + "\nDATOS\n" + json.dumps(data, ensure_ascii=False))
        return self.request(prompt, SCHEMA)
