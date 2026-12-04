# Ranuuu AI — Version 1.0

## PC-তে চালান
1. `pip install -r requirements.txt`
2. `.env.example` কপি করে `.env` নাম দিন, ভেতরে নিজের key ও গোপন কোড বসান
3. `uvicorn main:app --reload` চালিয়ে http://localhost:8000 খুলুন
4. সেটিংসে "অ্যাক্সেস কোড" বসান

## ফোনে ব্যবহার (deploy)
GitHub-এ আপলোড করুন (`.env` নয়!), তারপর Render বা Railway-তে নতুন Web Service বানান।
Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
Environment-এ `.env`-এর চারটি মান বসান। লিংক ফোনের Chrome-এ খুলে "Add to Home screen" চাপুন।
