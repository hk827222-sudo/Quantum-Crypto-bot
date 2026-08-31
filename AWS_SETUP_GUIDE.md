# 🚀 AWS EC2 पर 24x7 बॉट चलाने की सम्पूर्ण गाइड (Step-by-Step)

यह गाइड आपको AWS (Amazon Web Services) के मुंबई सर्वर पर अपना क्रिप्टो एल्गो बॉट 24 घंटे लगातार चलाने के लिए बनाई गई है।

---

## 📌 स्टेप 1: AWS पर मुफ़्त EC2 सर्वर बनाएँ (5 मिनट)

1. **AWS कंसोल पर जाएँ**:
   - [https://aws.amazon.com/](https://aws.amazon.com/) पर लॉगिन करें।
2. **रीजन (Region) चुनें**:
   - ऊपर दाएँ कोने में रीजन **Asia Pacific (Mumbai) ap-south-1** चुनें (यह CoinDCX के सबसे नज़दीक है)।
3. **EC2 सर्विस खोलें**:
   - सर्च बार में `EC2` टाइप करके **Launch Instance** पर क्लिक करें।
4. **इंस्टेंस सेटिंग्स भरें**:
   - **Name**: `Quantum-Crypto-Bot`
   - **OS**: **Ubuntu 24.04 LTS** (Free tier eligible)
   - **Instance Type**: **t2.micro** या **t3.micro** (Free tier eligible - 1 साल मुफ़्त)
   - **Key pair**: `Proceed without a key pair` (या नई key pair डाउनलोड कर लें)
5. **नेटवर्क / फ़ायरवॉल सेटिंग्स (Security Group)**:
   - `Allow SSH traffic from Anywhere` चेक रखें।
   - नीचे **Edit** पर क्लिक करें और **Add Security Group Rule** दबाएँ:
     - **Type**: `Custom TCP`
     - **Port range**: `5000`
     - **Source**: `Anywhere-IPv4` (`0.0.0.0/0`)
6. **Launch Instance** बटन पर क्लिक करें।

---

## 📌 स्टेप 2: सर्वर से कनेक्ट करें (1-क्लिक)

1. EC2 कंसोल में अपने बने हुए सर्वर (Instance) पर टिक करें।
2. ऊपर **Connect** बटन पर क्लिक करें और **EC2 Instance Connect** चुनकर **Connect** दबाएँ।
3. आपके ब्राउज़र में लिनक्स ब्लैक स्क्रीन (टर्मिनल) खुल जाएगी।

---

## 📌 स्टेप 3: बॉट फ़ाइलें अपलोड और 1-क्लिक डिप्लॉय करें

टर्मिनल में नीचे दी गई कमांड्स चलाएँ:

### 1. प्रोजेक्ट फ़ोल्डर बनाएँ:
```bash
mkdir -p crypto_bot && cd crypto_bot
```

### 2. ऑटोमैटिक डिप्लॉयमेंट स्क्रिप्ट चलाएँ:
(यदि आपने गिटहब पर कोड रखा है तो `git clone` करें, या सीधे फ़ाइलें अपलोड करके यह कमांड चलाएँ):
```bash
chmod +x deploy_aws.sh
./deploy_aws.sh
```

---

## 📌 स्टेप 4: लाइव डैशबोर्ड एक्सेस करें

स्क्रिप्ट खत्म होते ही आपको स्क्रीन पर आपका लाइव यूआरएल मिल जाएगा:
👉 `http://YOUR_AWS_PUBLIC_IP:5000`

अब आपका बॉट AWS क्लाउड पर 24 घंटे सातों दिन अपने आप चलता रहेगा, भले ही आपका पर्सनल कंप्यूटर/लैपटॉप बंद हो!

---

## 📋 उपयोगी कमांड्स (Maintenance Commands):

- **लाइव लॉग्स देखें**: `sudo journalctl -u cryptobot.service -f`
- **बॉट रीस्टार्ट करें**: `sudo systemctl restart cryptobot.service`
- **बॉट रोकें**: `sudo systemctl stop cryptobot.service`
- **स्टेटस चेक करें**: `sudo systemctl status cryptobot.service`
