"""Запуск велопроката из PyCharm или терминала."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    # При запуске из Dock PyCharm может не видеть Docker и его помощник авторизации.
    env = os.environ.copy()
    if sys.platform == "darwin":
        env["PATH"] = os.pathsep.join([
            env.get("PATH") or os.defpath,
            str(Path.home() / ".docker/bin"),
            "/Applications/Docker.app/Contents/Resources/bin",
        ])
    docker = shutil.which("docker", path=env.get("PATH"))
    if not docker:
        sys.exit("Docker не найден. Установите Docker Desktop и добавьте docker в PATH.")
    subprocess.run([sys.executable, "setup.py"], cwd=ROOT, check=True)
    try:
        subprocess.run([docker, "compose", "up", "-d", "--build", "--wait"],
                       cwd=ROOT, check=True, env=env)
    except subprocess.CalledProcessError as error:
        sys.exit(f"Ошибка Docker Compose ({error.returncode}). Проверьте Docker Desktop и вывод выше.")
    print("Велопрокат запущен. Swagger UI — http://127.0.0.1:8000/docs")


if __name__ == "__main__":
    main()
