"""Start the lab risk web app at http://127.0.0.1:5050"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False)
