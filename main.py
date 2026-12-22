"""Examin entry point.

Run:   python main.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def main():
    try:
        from examin.app import App
    except ModuleNotFoundError as e:
        print("A required library is not installed:", e.name)
        print("Run this command in the terminal:   pip install -r requirements.txt")
        sys.exit(1)
    db_path = os.environ.get("EXAMIN_DB", os.path.join(BASE, "examin.db"))
    App(db_path).mainloop()


if __name__ == "__main__":
    main()
