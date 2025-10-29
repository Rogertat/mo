import os
import sys
import subprocess


def main() -> int:
    """
    Orchestrator for running the backend test suite.
    - Runs all tests in `backend/tests`
    - Shows verbose output for each test (pass/fail)
    - Uses project-local pytest.ini and .coveragerc
    """
    repo_root = os.path.dirname(os.path.abspath(__file__))
    tests_dir = os.path.join(repo_root, "tests")

    # Ensure tests directory exists
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}")
        return 1

    # Build the pytest command. We rely on pytest.ini for most options.
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        tests_dir,
        "-v",           # verbose - show all tests pass/fail
        "--tb=short",   # shorter tracebacks for readability
    ]

    # If running inside venv, this will use the venv python. Otherwise, system python.
    print("Running:", " ".join(cmd))

    try:
        result = subprocess.run(cmd, cwd=repo_root)
        return result.returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
