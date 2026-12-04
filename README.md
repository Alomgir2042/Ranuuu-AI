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

## 3D Avatar (ধাপ ৬)
একটি `.vrm` মডেল `static/avatar.vrm` নামে রাখুন (VRoid Studio-তে নিজে বানানো মডেল নিরাপদ)।
অন্যের মডেল নিলে তার লাইসেন্স দেখুন, বিক্রির জন্য সবসময় অনুমতি থাকে না। ফাইল না থাকলে orb দেখাবে।

## ফাইল ও ছবি (ধাপ ৭)
txt/md/PDF (প্রথম ১৫ পাতা) সরাসরি চলে। ছবির জন্য `.env`-এ `LLM_VISION_MODEL` দিতে হবে (vision-সক্ষম মডেল)।

## Windows EXE (ধাপ ৮, Tauri v2)
আগে ওয়েব সংস্করণ deploy করুন, তারপর:
1. Rust ও Node ইনস্টল করে `npm create tauri-app@latest` চালান (vanilla টেমপ্লেট)।
2. `src-tauri/tauri.conf.json`-এ `app.windows[0].url` এ আপনার deploy করা https লিংক দিন।
3. `npm run tauri build` চালালে installer পাবেন।
সতর্কতা: Windows-এর WebView2-তে ব্রাউজারের Web Speech (বাংলা শোনা) চলবে কি না নিশ্চিত নয়, আগে পরীক্ষা করুন।
সব অ্যাপ থেকে push-to-talk চাইলে `tauri-plugin-global-shortcut` লাগবে।

## নিরাপত্তা তালিকা
- `.env` কখনো GitHub-এ নয় (`.gitignore`-এ আছে) • ACCESS_CODE অবশ্যই দিন • ফাইল সীমা ১২ হাজার অক্ষর/৩ MB ছবি
- প্রতি IP-তে মিনিটে ৩০ অনুরোধ • API key শুধু সার্ভারে • deploy-এর পর নিজেই ভুল কোড দিয়ে চেষ্টা করে দেখুন ঢুকতে পারছে কি না
