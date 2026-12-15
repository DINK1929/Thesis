import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    host = app.config.get("HOST", "0.0.0.0")
    port = app.config.get("PORT", 5000)
    debug = app.config.get("DEBUG", True)

    print(f"==================================================")
    print(f" Starting CCTV Website (Flask)")
    print(f" URL: http://{ '127.0.0.1' if host == '0.0.0.0' else host }:{port}")
    print(f" Debug mode: {debug}")
    print(f"==================================================")

    app.run(host=host, port=port, debug=debug, threaded=True)
