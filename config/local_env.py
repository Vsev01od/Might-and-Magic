from pathlib import Path
from secrets import token_urlsafe


def create_local_env() -> None:
    root = Path(__file__).resolve().parent.parent
    target = root / ".env"
    if target.exists():
        return

    sample = (root / ".env.example").read_text(encoding="utf-8")
    key = f"DJANGO_SECRET_KEY={token_urlsafe(48)}"
    lines = [key if line == "DJANGO_SECRET_KEY=" else line for line in sample.splitlines()]
    try:
        with target.open("x", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
    except FileExistsError:
        return


if __name__ == "__main__":
    create_local_env()
