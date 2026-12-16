#!/usr/bin/env python3
"""ENGINE tool: Hindi voice -> Roman Hindi captions (Hindi words written in English letters), timings untouched.
Captions must say exactly what is spoken - this changes only the ALPHABET, never the words, their order or meaning.

usage:
  python3 roman_hindi.py draft <words.json> <review.tsv>
        one line per word: index, start, end, heard (Devanagari), roman (draft). Common words come from a
        dictionary, the rest from rules (inherent 'a' + schwa deletion). REVIEW EVERY LINE of the roman column:
        - casual everyday spelling the audience types: hai, nahi, kya, paisa, bahut, kyunki, zyada
        - English words said in Hindi -> normal English spelling: क्रेडिट कार्ड -> credit card, लोन -> loan
        - numbers stay numbers (500, 2027); ₹500 -> "500 rupaye" only if "rupaye" was spoken
        - one row = one spoken word; keep punctuation that was in the heard column (it drives caption breaks)
  python3 roman_hindi.py apply <words.json> <review.tsv> <words_roman.json>
        writes the reviewed roman words with the ORIGINAL timings; fails if any Devanagari is left, a row is
        empty, or the word count changed.
  python3 roman_hindi.py word <देवनागरी text>      quick look at the draft for any text"""
import sys, re, json, csv

# ---- common words: the spelling people actually use in Hinglish comments/captions ----
DICT = {
    'है': 'hai', 'हैं': 'hain', 'था': 'tha', 'थी': 'thi', 'थे': 'the', 'हो': 'ho', 'हूँ': 'hoon', 'हूं': 'hoon', 'में': 'mein', 'मैं': 'main',
    'नहीं': 'nahi', 'नही': 'nahi', 'ना': 'na', 'न': 'na', 'क्या': 'kya', 'क्यों': 'kyun', 'क्यूँ': 'kyun', 'कैसे': 'kaise', 'कैसा': 'kaisa',
    'कितना': 'kitna', 'कितने': 'kitne', 'कितनी': 'kitni', 'कौन': 'kaun', 'कहाँ': 'kahan', 'कहां': 'kahan', 'कब': 'kab', 'जब': 'jab', 'तब': 'tab',
    'अब': 'ab', 'और': 'aur', 'या': 'ya', 'के': 'ke', 'की': 'ki', 'का': 'ka', 'को': 'ko', 'से': 'se', 'पर': 'par', 'तक': 'tak', 'ने': 'ne',
    'कि': 'ki', 'भी': 'bhi', 'तो': 'toh', 'ही': 'hi', 'यह': 'yeh', 'ये': 'ye', 'वह': 'woh', 'वो': 'wo', 'वे': 've', 'इस': 'is', 'उस': 'us',
    'इसे': 'ise', 'उसे': 'use', 'इसका': 'iska', 'उसका': 'uska', 'इसकी': 'iski', 'उसकी': 'uski', 'इसके': 'iske', 'उसके': 'uske',
    'आप': 'aap', 'आपका': 'aapka', 'आपकी': 'aapki', 'आपके': 'aapke', 'आपको': 'aapko', 'तुम': 'tum', 'तू': 'tu', 'हम': 'hum', 'मुझे': 'mujhe',
    'मेरा': 'mera', 'मेरी': 'meri', 'मेरे': 'mere', 'तुम्हारा': 'tumhara', 'तुम्हें': 'tumhe', 'हमें': 'humein', 'हमारा': 'hamara', 'अपना': 'apna',
    'अपनी': 'apni', 'अपने': 'apne', 'लोग': 'log', 'लोगों': 'logon', 'एक': 'ek', 'दो': 'do', 'तीन': 'teen', 'चार': 'chaar', 'पांच': 'paanch',
    'पाँच': 'paanch', 'दस': 'das', 'सौ': 'sau', 'हज़ार': 'hazaar', 'हजार': 'hazaar', 'लाख': 'lakh', 'करोड़': 'crore', 'पैसा': 'paisa',
    'पैसे': 'paise', 'रुपये': 'rupaye', 'रुपए': 'rupaye', 'रुपया': 'rupaya', 'बहुत': 'bahut', 'ज़्यादा': 'zyada', 'ज्यादा': 'zyada', 'कम': 'kam',
    'सब': 'sab', 'सबसे': 'sabse', 'कुछ': 'kuch', 'कोई': 'koi', 'हर': 'har', 'अगर': 'agar', 'लेकिन': 'lekin', 'पर': 'par', 'क्योंकि': 'kyunki',
    'इसलिए': 'isliye', 'मतलब': 'matlab', 'सिर्फ': 'sirf', 'सिर्फ़': 'sirf', 'बस': 'bas', 'फिर': 'phir', 'अभी': 'abhi', 'आज': 'aaj', 'कल': 'kal',
    'साल': 'saal', 'महीने': 'mahine', 'महीना': 'mahina', 'दिन': 'din', 'हाँ': 'haan', 'हां': 'haan', 'जी': 'ji', 'यहाँ': 'yahan', 'यहां': 'yahan',
    'वहाँ': 'wahan', 'वहां': 'wahan', 'ऐसा': 'aisa', 'ऐसे': 'aise', 'वैसे': 'waise', 'जैसे': 'jaise', 'करना': 'karna', 'करते': 'karte',
    'करता': 'karta', 'करती': 'karti', 'किया': 'kiya', 'कर': 'kar', 'करो': 'karo', 'होता': 'hota', 'होती': 'hoti', 'होते': 'hote', 'होगा': 'hoga',
    'होगी': 'hogi', 'होंगे': 'honge', 'गया': 'gaya', 'गई': 'gayi', 'गए': 'gaye', 'रहा': 'raha', 'रही': 'rahi', 'रहे': 'rahe', 'सकते': 'sakte',
    'सकता': 'sakta', 'सकती': 'sakti', 'चाहिए': 'chahiye', 'देना': 'dena', 'लेना': 'lena', 'मिलता': 'milta', 'मिलेगा': 'milega', 'पता': 'pata',
    'समझ': 'samajh', 'सोचो': 'socho', 'देखो': 'dekho', 'बात': 'baat', 'बारे': 'baare', 'लिए': 'liye', 'साथ': 'saath', 'बाद': 'baad', 'पहले': 'pehle',
    'ज़रूर': 'zaroor', 'जरूर': 'zaroor', 'ठीक': 'theek', 'अच्छा': 'achha', 'अच्छी': 'achhi', 'बुरा': 'bura', 'बड़ा': 'bada', 'बड़ी': 'badi',
    'छोटा': 'chhota', 'ब्याज': 'byaaj', 'कर्ज़': 'karz', 'कर्ज': 'karz', 'बचत': 'bachat', 'खर्च': 'kharch', 'कमाई': 'kamai', 'नौकरी': 'naukri',
    'दोस्तों': 'doston', 'दोस्त': 'dost', 'भाई': 'bhai', 'यार': 'yaar', 'सच': 'sach', 'गलत': 'galat', 'ग़लत': 'galat', 'सही': 'sahi',
    'क्रेडिट': 'credit', 'कार्ड': 'card', 'डेबिट': 'debit', 'लोन': 'loan', 'बैंक': 'bank', 'इंटरेस्ट': 'interest', 'स्कोर': 'score',
    'इन्वेस्ट': 'invest', 'इन्वेस्टमेंट': 'investment', 'मार्केट': 'market', 'स्टॉक': 'stock', 'शेयर': 'share', 'फंड': 'fund', 'म्यूचुअल': 'mutual',
    'टैक्स': 'tax', 'सैलरी': 'salary', 'ईएमआई': 'EMI', 'यूपीआई': 'UPI', 'एसआईपी': 'SIP', 'ऐप': 'app', 'फोन': 'phone', 'फ़ोन': 'phone',
    'चाय': 'chai', 'वही': 'wahi', 'वहीं': 'wahin', 'कैफ़े': 'cafe', 'कैफे': 'cafe', 'लिया': 'liya', 'दिया': 'diya', 'गुल्लक': 'gullak', 'हिसाब': 'hisaab',
    'मनी': 'money', 'बजट': 'budget', 'रिटर्न': 'return', 'रिस्क': 'risk', 'प्रॉफिट': 'profit', 'लॉस': 'loss', 'बिल': 'bill',
}
V_IND = {'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ee', 'उ': 'u', 'ऊ': 'oo', 'ऋ': 'ri', 'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au', 'ऑ': 'o', 'ऍ': 'e'}
MATRA = {'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ॉ': 'o', 'ॅ': 'e'}
CONS = {'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n', 'ट': 't', 'ठ': 'th',
        'ड': 'd', 'ढ': 'dh', 'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n', 'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh',
        'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh', 'ष': 'sh', 'स': 's', 'ह': 'h', 'ळ': 'l'}
NUKTA = {'क': 'q', 'ख': 'kh', 'ग': 'gh', 'ज': 'z', 'ड': 'd', 'ढ': 'dh', 'फ': 'f', 'य': 'y'}
PRE = {'क़': 'q', 'ख़': 'kh', 'ग़': 'gh', 'ज़': 'z', 'ड़': 'd', 'ढ़': 'dh', 'फ़': 'f', 'य़': 'y'}
DIG = str.maketrans('०१२३४५६७८९', '0123456789')
HAL, ANU, CAN, VIS, NUK = '्', 'ं', 'ँ', 'ः', '़'
DEVA = re.compile(r'[ऀ-ॿ]')

def translit(word):
    """one Devanagari word -> casual Roman draft (inherent 'a' + right-to-left schwa deletion)"""
    units = []   # [cons, vowel, nasal]; vowel None = halant (joins the next consonant)
    i, n = 0, len(word)
    while i < n:
        ch = word[i]
        if ch in PRE: c = PRE[ch]; i += 1
        elif ch in CONS:
            c = CONS[ch]; i += 1
            if i < n and word[i] == NUK: c = NUKTA.get(ch, c); i += 1
        elif ch in V_IND: units.append(['', V_IND[ch], '']); i += 1; continue
        elif ch in (ANU, CAN):
            if units: units[-1][2] = 'n'
            i += 1; continue
        elif ch == VIS:
            if units: units[-1][2] += 'h'
            i += 1; continue
        else: units.append([ch.translate(DIG) if ch not in '।॥' else '.', '', '']); i += 1; continue
        v = 'a'
        if i < n and word[i] in MATRA: v = MATRA[word[i]]; i += 1
        elif i < n and word[i] == HAL: v = None; i += 1
        if units and units[-1][1] is None and units[-1][0]: units[-1][0] += c; units[-1][1] = v   # conjunct: pr, sth, ksh ...
        else: units.append([c, v, ''])
    for u in units:
        if u[1] is None: u[1] = ''                          # word-final halant
        u[0] = u[0].replace('jn', 'gy')                     # ज्ञ -> gy (gyaan)
    syl = [u for u in units if u[0] or u[1]]
    is_cons = lambda u: u[0] and u[0][0].isalpha()
    # schwa deletion: final 'a' after a single consonant (not after a conjunct, not a 1-letter word)
    if len(syl) > 1 and syl[-1][1] == 'a' and is_cons(syl[-1]) and not syl[-1][2] and len(syl[-1][0].replace('h', '')) <= 1: syl[-1][1] = ''
    # medial: V C a C V  ->  delete, right to left (never builds a 3-consonant cluster)
    for k in range(len(syl) - 2, 0, -1):
        u, p, q = syl[k], syl[k - 1], syl[k + 1]
        if u[1] == 'a' and not u[2] and is_cons(u) and len(u[0].replace('h', '')) <= 1 and p[1] and q[1] and is_cons(q): u[1] = ''
    out = ''
    for k, (c, v, nas) in enumerate(syl):
        if k == len(syl) - 1 and not nas and v in ('ee', 'oo', 'aa') and (len(syl) > 1 or c or v != 'aa'):
            v = {'ee': 'i', 'oo': 'u', 'aa': 'a'}[v]                                 # final: ki, bhi, aalu, paisa, ladka
        if nas == 'n' and k + 1 < len(syl) and syl[k + 1][0][:1] in ('p', 'b', 'm'): nas = 'm'   # ambani, kambal
        out += c + v + nas
    return out

def draft(tok):
    tok = tok.replace('।', '.').replace('॥', '.')
    m = re.match(r'^([^\wऀ-ॿ₹]*)(.*?)([^\wऀ-ॿ]*)$', tok)
    pre, core, post = m.group(1), m.group(2), m.group(3).replace('।', '.').replace('॥', '.')
    if not DEVA.search(core) and '₹' not in core: return tok
    if core.startswith('₹'): return pre + core[1:].translate(DIG) + ' rupaye' + post
    parts = re.split(r'([ऀ-ॿ]+)', core)
    return pre + ''.join(DICT.get(x, translit(x)) if DEVA.search(x) else x.translate(DIG) for x in parts) + post

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(2)
    if a[0] == 'word': print(' '.join(draft(t) for t in ' '.join(a[1:]).split())); sys.exit()
    W = json.load(open(a[1])); W = [x if isinstance(x, dict) else {'w': x[0], 's': x[1], 'e': x[2]} for x in W]
    if a[0] == 'draft':
        with open(a[2], 'w', newline='') as f:
            w = csv.writer(f, delimiter='\t', lineterminator='\n'); w.writerow(['i', 'start', 'end', 'heard', 'roman'])
            for i, x in enumerate(W): w.writerow([i, x['s'], x['e'], x['w'], draft(x['w'])])
        left = sum(1 for x in W if DEVA.search(x['w']))
        print(f'{len(W)} words, {left} in Devanagari -> {a[2]}  (review the roman column, then: apply)')
    elif a[0] == 'apply':
        rows = list(csv.DictReader(open(a[2]), delimiter='\t')); bad = []
        if len(rows) != len(W): sys.exit(f'FAIL: {len(rows)} rows for {len(W)} words - one row per spoken word, do not add or drop rows')
        out = []
        for r, x in zip(rows, W):
            rm = (r['roman'] or '').strip()
            if not rm: bad.append(f'row {r["i"]}: empty')
            if DEVA.search(rm) or re.search(r'[؀-ۿ]', rm): bad.append(f'row {r["i"]}: still not Roman: {rm}')
            parts = rm.split()
            if len(parts) <= 1: out.append({**x, 'w': rm, 'heard': x['w']}); continue
            # one heard token, several spoken words ("₹500" = "500 rupaye"): split its span by letter count, so that
            # every caption/script tool keeps 1 token = 1 word; the span itself (= the sync) is unchanged
            L = [max(1, len(re.sub(r'\W', '', q))) for q in parts]; t = x['s']
            for q, l in zip(parts, L):
                d = (x['e'] - x['s']) * l / sum(L); out.append({**x, 'w': q, 's': round(t, 3), 'e': round(t + d, 3), 'heard': x['w']}); t += d
        if bad: sys.exit('FAIL:\n  ' + '\n  '.join(bad))
        json.dump(out, open(a[3], 'w'), ensure_ascii=False, indent=0)
        txt = a[3].rsplit('.', 1)[0] + '.txt'; open(txt, 'w').write(' '.join(x['w'] for x in out) + '\n')
        print(f'{len(out)} Roman Hindi words -> {a[3]} + {txt} (timings unchanged; copy {txt} into script.txt and add [shot] markers)')
