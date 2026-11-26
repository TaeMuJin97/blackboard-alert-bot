import requests


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self.session = requests.Session()

    def send(self, text: str) -> bool:
        try:
            res = self.session.post(
                f"{self.base_url}/sendMessage",
                json={"chat_id": self.chat_id, "text": text},
                timeout=10,
            )
            res.raise_for_status()
            return True
        except requests.RequestException as e:
            print(f"[텔레그램 전송 실패] {e}")
            return False