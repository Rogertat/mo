import os
import sys
import subprocess


def main() -> int:
    """
    Orchestrator for running the backend test suite.
    - Runs all tests in `backend/tests`
    - Shows verbose output for each test (pass/fail)
    - Uses project-local pytest.ini and .coveragerc
    - Automatically detects and uses venv Python if available
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tests_dir = os.path.join(repo_root, "tests")

    # Ensure tests directory exists
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}")
        return 1

    # Check for venv and use it if available
    venv_python = None
    if sys.platform == "win32":
        venv_python_path = os.path.join(repo_root, "venv", "Scripts", "python.exe")
    else:
        venv_python_path = os.path.join(repo_root, "venv", "bin", "python")
    
    if os.path.exists(venv_python_path):
        venv_python = venv_python_path
        print(f"Using venv Python: {venv_python}")
    else:
        venv_python = sys.executable
        print(f"Using system Python: {venv_python}")

    # Build the pytest command. We rely on pytest.ini for most options.
    cmd = [
        venv_python,
        "-m",
        "pytest",
        tests_dir,
        "-v",           # verbose - show all tests pass/fail
        "--tb=short",   # shorter tracebacks for readability
    ]

    print("Running:", " ".join(cmd))

    try:
        result = subprocess.run(cmd, cwd=repo_root)
        return result.returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
