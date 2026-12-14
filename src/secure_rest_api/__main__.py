"""Development entry point for the secure REST API."""

from secure_rest_api import create_app


def main() -> None:
    """Run the Flask development server."""
    app = create_app()
    app.run()


if __name__ == "__main__":
    main()
