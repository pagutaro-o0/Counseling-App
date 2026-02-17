from dotenv import load_dotenv
load_dotenv()  # ← プロジェクト直下の .env を読み込む

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)