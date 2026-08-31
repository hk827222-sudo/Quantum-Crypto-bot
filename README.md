# ⚡ Quantum Algo - CoinDCX Futures Algorithmic Trading Bot

CoinDCX फ्यूचर्स (Perpetuals) के लिए एक पूर्ण, स्वचालित, सुरक्षित और मॉड्यूलर क्रिप्टो एल्गो ट्रेडिंग बॉट।

---

## 🌟 मुख्य विशेषताएँ (Key Features)

1. **रियल लाइव ट्रेडिंग मोड (Real Live Futures Execution)**:
   - CoinDCX Futures REST API के माध्यम से रियल फंड्स के साथ सुरक्षित ऑटोमेटेड ऑर्डर्स।
   - ₹1000 का मैक्सिमम मार्जिन कैप, ₹50 का फिक्स्ड रिस्क (SL) और ₹150 का टारगेट (TP)।

2. **टेलीग्राम बॉट इंस्टेंट अलर्ट्स (Telegram Mobile Notifications)**:
   - ट्रेड ओपन, स्टॉप लॉस, टेक प्रॉफिट, ट्रेलिंग SL मूवमेंट और डेली समरी का रियल-टाइम मोबाइल नोटिफिकेशन।

3. **हाई लिक्विडिटी कॉइन प्रोटेक्शन (High Liquidity Whitelist Only)**:
   - स्लिपेज और मैनिपुलेशन से बचने के लिए केवल टॉप टियर-1 पेयर्स (BTC, ETH, SOL, BNB, XRP) पर ही ट्रेडिंग।
   - कम लिक्विडिटी वाले नए / इललिक्विड कॉइन्स को इंजन स्तर पर सख्त रूप से ब्लॉक किया गया है।

4. **कठोर रिस्क मैनेजमेंट (Risk Manager)**:
   - डायनामिक पोजीशन साइजिंग (प्रति ट्रेड 1-2% रिस्क)
   - स्वचालित ट्रेलिंग स्टॉप-लॉस (Trailing Stop Loss)
   - डेली मैक्सिमम ड्रॉडाउन सर्किट ब्रेकर (Max Daily Loss Protection)
   - पैनिक किल स्विच (सभी पोजीशन्स को एक क्लिक में क्लोज करें)

5. **मल्टीपल एल्गोरिदमिक स्ट्रैटेजीज**:
   - **Sideways Range Master**: ADX < 22 + Donchian + StochRSI (साइडवेज मार्केट के लिए)
   - **Triple Supertrend Scalper**: 3-टियर सुपरट्रेंड + 200 EMA (70%+ विन रेट)
   - **SMC Liquidity & FVG Sniper**: स्मार्ट मनी कॉन्सेप्ट्स + फेयर वैल्यू गैप
   - **Momentum Trend**: Supertrend + EMA 9/21 + RSI
   - **Mean Reversion**: Bollinger Bands + RSI Overbought/Oversold
   - **Breakout ATR**: 20-बार डोनचियन ब्रेकआउट + वॉल्यूम स्पाइक

6. **आधुनिक डार्क ग्लासमोर्फिज़्म वेब डैशबोर्ड**:
   - लाइव इक्विटी कार्ड्स, एक्टिव पोजीशन्स, लाइव रियल-टाइम चार्ट, स्ट्रैटेजी स्विचर और Telegram टेस्ट बटन।

---

## 📁 प्रोजेक्ट संरचना (Project Architecture)

```
Crypto Bot Algo/
│
├── config.py             # ग्लोबल कॉन्फ़िगरेशन, डिफ़ॉल्ट पेयर्स और रिस्क सेटिंग्स
├── .env.example          # API क्रेडेंशियल्स और सेटिंग्स का टेम्पलेट
├── coindcx_client.py     # CoinDCX REST API क्लाइंट (पब्लिक व प्राइवेट एंडपॉइंट्स)
├── paper_engine.py       # वर्चुअल पेपर ट्रेडिंग अकाउंट एवं PnL सिमुलेटर
├── indicators.py         # सुपरट्रेंड, EMA, RSI, बोलिंजर बैंड्स, MACD, ATR
├── risk_manager.py       # रिस्क साइजिंग, ट्रेलिंग स्टॉप-लॉस, सर्किट ब्रेकर
├── backtester.py         # हिस्टोरिकल डेटा बैकटेस्टर
├── bot_engine.py         # कोर बॉट लूप, थ्रेडिंग व सिग्नल्स का समन्वय
├── app.py                # Flask Web UI & TradingView Webhook सर्वर
├── main.py               # CLI रनर एवं मुख्य स्टार्टर
├── test_bot.py           # ऑटोमेटेड यूनिट व इंटीग्रेशन टेस्ट्स
│
├── strategies/
│   ├── __init__.py       # स्ट्रैटेजी रजिस्ट्री
│   ├── strategy_base.py  # बेस स्ट्रैटेजी क्लास एवं TradingSignal
│   ├── momentum_trend.py # सुपरट्रेंड + EMA + RSI
│   ├── mean_reversion.py # बोलिंजर + RSI
│   └── breakout_atr.py   # वॉल्यूम ब्रेकआउट
│
├── templates/
│   └── index.html        # आधुनिक वेब टर्मिनल UI
└── static/
    ├── css/style.css     # डार्क ग्लासमोर्फिज़्म CSS
    └── js/dashboard.js   # रियल-टाइम टेलीमेट्री और कैनवास चार्ट
```

---

## 🚀 शुरू कैसे करें (Quickstart Guide)

### 1. लाइब्रेरी आवश्यकताएँ (Prerequisites)
सुनिश्चित करें कि Python 3.10+ स्थापित है और आवश्यक पैकेज उपलब्ध हैं:
```bash
pip install requests pandas numpy flask flask-cors
```

### 2. वेब डैशबोर्ड और बॉट शुरू करना
```bash
python main.py
```
इसके बाद अपने ब्राउज़र में खोलें:
👉 **`http://localhost:5000`**

---

## 🧪 बैकटेस्टिंग (Backtesting)
CLI से किसी भी स्ट्रैटेजी का बैकटेस्ट चलाने के लिए:
```bash
# Momentum Trend Strategy on BTC/USDT (15m Timeframe)
python main.py --backtest --strategy momentum_trend --pair B-BTC_USDT --timeframe 15m --candles 300

# Mean Reversion Strategy
python main.py --backtest --strategy mean_reversion --pair B-ETH_USDT --timeframe 15m --candles 300
```

---

## 🩺 टेस्ट्स चलाना (Run Self Tests)
```bash
python test_bot.py
```

---

## 📡 TradingView Webhook सेटअप

1. वेब डैशबोर्ड खोलें और Webhook URL कॉपी करें: `http://<your-ip>:5000/api/webhook`
2. TradingView Alert JSON मैसेज में निम्नलिखित पेलोड डालें:
```json
{
  "passphrase": "supersecret_crypto_webhook_key",
  "action": "BUY",
  "pair": "B-BTC_USDT",
  "price": 65000,
  "stop_loss": 64000,
  "take_profit": 67000
}
```

---

## 🔐 लाइव ट्रेडिंग (Live Trading Configuration)

जब आप पेपर ट्रेडिंग में रणनीति से संतुष्ट हो जाएं और असली ट्रेडिंग करना चाहें:
1. `.env.example` को कॉपी करके `.env` बनाएं।
2. अपना `COINDCX_API_KEY` और `COINDCX_API_SECRET` दर्ज करें।
3. वेब डैशबोर्ड पर **Switch Mode** बटन पर क्लिक करें।
