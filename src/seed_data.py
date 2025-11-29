from typing import List, Dict

OFFICIAL_SCHEMES: List[Dict] = [
    {
        "scheme_name": "PM-KISAN",
        "description": "प्रति वर्ष 6000 रुपये की आय सहायता सीधे खाते में।",
        "keywords": ["pm kisan", "pm-kisan", "pradhan mantri kisan", "kisan nidhi", "income support", "पीएम किसान"],
        "authentic": True,
        "source": "https://pmkisan.gov.in/",
    },
    {
        "scheme_name": "PMFBY",
        "description": "प्रधानमंत्री फसल बीमा योजना – फसल नुकसान पर बीमा।",
        "keywords": ["pmfby", "fasal bima", "crop insurance", "फसल बीमा", "प्रधानमंत्री फसल बीमा"],
        "authentic": True,
        "source": "https://pmfby.gov.in/",
    },
    {
        "scheme_name": "Soil Health Card",
        "description": "मिट्टी परीक्षण और उर्वरक सलाह के लिए कार्ड।",
        "keywords": ["soil health", "मिट्टी", "soil card", "health card", "soil testing"],
        "authentic": True,
        "source": "https://soilhealth.dac.gov.in/",
    },
    {
        "scheme_name": "KCC",
        "description": "किसान क्रेडिट कार्ड – कम ब्याज पर ऋण।",
        "keywords": ["kcc", "kisan credit", "credit card", "किसान क्रेडिट", "किसान कर्ज"],
        "authentic": True,
        "source": "https://www.myscheme.gov.in/schemes/kcc",
    },
    {
        "scheme_name": "PMKSY",
        "description": "प्रधानमंत्री कृषि सिंचाई योजना – हर खेत को पानी।",
        "keywords": ["pmksy", "sinchai yojana", "हर खेत को पानी", "irrigation"],
        "authentic": True,
        "source": "https://pmksy.gov.in/",
    },
    {
        "scheme_name": "eNAM",
        "description": "राष्ट्रीय कृषि बाजार – ऑनलाइन मंडी प्लेटफ़ॉर्म।",
        "keywords": ["enam", "national agriculture market", "online mandi", "ई-नाम"],
        "authentic": True,
        "source": "https://enam.gov.in/",
    },
    {
        "scheme_name": "PKVY",
        "description": "परंपरागत कृषि विकास योजना – जैविक खेती को बढ़ावा।",
        "keywords": ["pkvy", "organic farming", "जैविक", "paramparagat"],
        "authentic": True,
        "source": "https://pgsindia-ncof.gov.in/PKVY/index.aspx",
    },
    {
        "scheme_name": "RKVY",
        "description": "राष्ट्रिय कृषि विकास योजना – कृषि निवेश और नवाचार।",
        "keywords": ["rkvy", "rashtriya krishi vikas yojana", "innovation", "investment"],
        "authentic": True,
        "source": "https://rkvy.nic.in/",
    },
    {
        "scheme_name": "PMKMY",
        "description": "प्रधानमंत्री किसान मानधन – छोटे किसानों के लिए पेंशन।",
        "keywords": ["pmkmy", "kisan pension", "मानधन", "pension"],
        "authentic": True,
        "source": "https://pmkmy.gov.in/",
    },
    {
        "scheme_name": "NMSA",
        "description": "राष्ट्रीय सतत कृषि मिशन – जल संरक्षण, जैविक, एग्री-फॉरेस्ट्री।",
        "keywords": ["nmsa", "sustainable agriculture", "जल संरक्षण", "agroforestry"],
        "authentic": True,
        "source": "https://nmsa.dac.gov.in/",
    },
]

KNOWN_SCAMS: List[Dict] = [
    {
        "scam_type": "WhatsApp registration scam",
        "indicators": ["whatsapp registration", "वॉट्सएप रजिस्ट्रेशन", "send aadhaar", "आधार भेजो", "send documents", "कागज भेजो"],
        "explanation": "सरकार WhatsApp पर रजिस्ट्रेशन नहीं करती और कभी दस्तावेज़ या फीस नहीं मांगती।",
    },
    {
        "scam_type": "Processing fee scam",
        "indicators": ["processing fee", "फीस जमा", "deposit fees", "डिपॉजिट", "token fee", "रजिस्ट्रेशन शुल्क"],
        "explanation": "सरकारी योजनाओं के लिए कोई प्रोसेसिंग/रजिस्ट्रेशन फीस नहीं ली जाती।",
    },
    {
        "scam_type": "Agent deposit scam",
        "indicators": ["agent", "एजेंट", "deposit", "जमा", "payment first", "पहले भुगतान"],
        "explanation": "एजेंट और अग्रिम जमा की मांग वाले संदेश फर्जी होते हैं।",
    },
    {
        "scam_type": "KYC update phishing",
        "indicators": ["kyc update", "update kyc", "link", "लिंक", "otp", "ओटीपी"],
        "explanation": "KYC/OTP लिंक पर क्लिक कराना और डेटा लेना फ़िशिंग है। आधिकारिक साइट से ही अपडेट करें।",
    },
    {
        "scam_type": "Fake subsidy portal",
        "indicators": ["new portal", "fake portal", "subsidy portal", "सब्सिडी पोर्टल", "app install"],
        "explanation": "फर्जी पोर्टल/ऐप बनाकर सब्सिडी देने का दावा करते हैं; केवल सरकारी साइटों पर भरोसा करें।",
    },
    {
        "scam_type": "QR/UPI advance payment",
        "indicators": ["upi", "qr code", "advance payment", "अग्रिम भुगतान"],
        "explanation": "योजना लाभ के लिए QR/UPI पर अग्रिम भुगतान मांगना धोखाधड़ी है।",
    },
]