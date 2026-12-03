#!/usr/bin/env python3
"""
Product Manager Web Application - Startup Script

This script provides an easy way to start the Product Manager application
with proper configuration and error handling.

Supports both normal execution and debug mode (IDE debuggers).
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path


def setup_working_directory() -> None:
    """Ensure we're running from the backend directory."""
    script_dir = Path(__file__).parent.absolute()

    os.chdir(script_dir)

    if not Path("app/main.py").exists():
        print(f"⚠️  Warning: app/main.py not found in {script_dir}")
        print(f"   Current working directory: {os.getcwd()}")
    else:
        print(f"✅ Working directory: {os.getcwd()}")


def check_dependencies() -> bool:
    """Check if required dependencies are installed."""
    if importlib.util.find_spec("fastapi") is None or importlib.util.find_spec("uvicorn") is None:
        print("❌ Missing dependency: fastapi or uvicorn not found")
        print("Please run: pip install -r requirements.txt")
        return False
    print("✅ Dependencies are installed")
    return True


def check_env_file() -> None:
    """Check if .env file exists."""
    env_file = Path(".env")
    if not env_file.exists():
        print("⚠️  Warning: .env file not found")
        print("Creating minimal .env file for development...")

        env_content = """# Development Environment Configuration
ENVIRONMENT=development
DEBUG=true
SECRET_KEY=dev-secret-key-change-in-production
ACCESS_TOKEN_EXPIRE_MINUTES=30
LOG_LEVEL=INFO
"""

        with open(".env", "w") as f:
            f.write(env_content)
        print("✅ Created .env file with development settings")
    else:
        print("✅ .env file found")


def is_debug_mode() -> bool:
    """Check if running in debug mode (debugger attached)."""
    if sys.gettrace() is not None:
        return True
    if "debugpy" in sys.modules or "pydevd" in sys.modules:
        return True
    if os.getenv("PYTHONBREAKPOINT") or os.getenv("DEBUG"):
        return True
    return False


def start_application(debug_mode: bool = False) -> None:
    """Start the FastAPI application.

    Args:
        debug_mode: If True, run directly (for debuggers). If False, use subprocess.
    """
    print("\n🚀 Starting Product Manager Web Application...")
    print("📍 Application will be available at: http://localhost:8000")
    print("📚 API Documentation: http://localhost:8000/docs")
    print("🔍 Health Check: http://localhost:8000/health")

    if debug_mode:
        print("🐛 Running in DEBUG mode (debugger attached)")
        print("\nPress Ctrl+C to stop the server\n")
    else:
        print("\nPress Ctrl+C to stop the server\n")

    try:
        if debug_mode:
            import uvicorn

            uvicorn.run(
                "app.main:app",
                host="0.0.0.0",
                port=8000,
                reload=True,
                log_level="info",
            )
        else:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "8000",
                    "--reload",
                ],
                cwd=os.getcwd(),
            )
    except KeyboardInterrupt:
        print("\n\n👋 Application stopped by user")
    except Exception as e:
        print(f"\n❌ Error starting application: {e}")
        sys.exit(1)


def main() -> None:
    """Main startup function."""
    print("=" * 50)
    print("🏪 Product Manager Web Application!")
    print("=" * 50)

    setup_working_directory()

    if not check_dependencies():
        sys.exit(1)

    check_env_file()

    debug_mode = is_debug_mode()
    start_application(debug_mode=debug_mode)


if __name__ == "__main__":
    main()
