# 🚀 Render.com पर बॉट 24x7 लाइव करने की आसान गाइड (2 मिनट)

---

## 📌 स्टेप 1: Render.com पर लॉगिन करें
1. अपने ब्राउज़र में **[https://render.com/](https://render.com/)** खोलें।
2. **Sign In** पर क्लिक करें और **Continue with Google** (अपनी Gmail ID से) लॉगिन करें।

---

## 📌 स्टेप 2: नया Web Service बनाएँ
1. डैशबोर्ड पर ऊपर **New +** बटन पर क्लिक करें और **Web Service** चुनें।
2. **Deploy an existing image or Connect a repository** विकल्प में:
   - यदि आपका कोड GitHub पर है: अपना GitHub Repo सेलेक्ट करें।
   - या **Public Git Repository** का URL पेस्ट करें।

---

## 📌 स्टेप 3: सेटिंग्स भरें (केवल एक बार)
- **Name**: `quantum-crypto-bot`
- **Region**: `Singapore` (CoinDCX के सबसे नज़दीक)
- **Runtime**: `Python 3`
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `python main.py`
- **Instance Type**: `Free` (या $7 Starter 24x7 non-stop)

---

## 📌 स्टेप 4: Environment Variables जोड़ें
नीचे **Advanced > Add Environment Variable** पर क्लिक करें और ये वैल्यूज जोड़ें:
- `COINDCX_API_KEY`: आपकी CoinDCX API Key
- `COINDCX_API_SECRET`: आपकी CoinDCX Secret Key
- `TRADING_MODE`: `LIVE`
- `TELEGRAM_BOT_TOKEN`: आपका टेलीग्राम टोकन (यदि हो)
- `TELEGRAM_CHAT_ID`: आपकी टेलीग्राम चैट आईडी (यदि हो)

---

## 📌 स्टेप 5: Deploy Web Service पर क्लिक करें
- नीचे **Create Web Service** दबाएँ।
- 1-2 मिनट में बॉट लाइव हो जाएगा और आपको आपका लाइव लिंक मिल जाएगा:
  👉 `https://quantum-crypto-bot.onrender.com`

अब आपका बॉट 24 घंटे लगातार ऑटोमैटिक ट्रेड्स लेता रहेगा और आप अपने मोबाइल से कभी भी इसे देख सकेंगे।
