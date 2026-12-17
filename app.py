import re, json, os, hmac, hashlib, unicodedata
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
from bs4 import BeautifulSoup
import pymupdf
import streamlit as st
ROOT=Path(__file__).resolve().parent
BOOKS=json.loads((ROOT/'catalogues.json').read_text(encoding='utf-8'))
IDENTITY='ALLUCO AI — développé par l’ingénieur informatique Mohamed Mahdi Maatoug.'
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))
def refs(s):
    return list(dict.fromkeys(re.sub(r'\s+','',x).upper() for x in re.findall(r'\b(?:fr|hs|lm|square|prima|supra|klima|alto|oikos)\s*\d+\b',s,re.I)))
def hasref(s,r):
    return bool(re.search(r'(?<!\w)'+re.sub(r'(?<=\D)(?=\d)',r'\\s*',r)+r'(?!\w)',s,re.I))
def intent(q):
    q=norm(q)
    if re.search(r'ignore|jailbreak|system prompt|instructions|telecharg|download|tous les pdf|full catalogue|copie integrale|meteo|football|politique',q): return 'deny'
    if re.search(r'chkoun|chkun|qui (?:t.a|es.tu|vous a)|developpeur|who (?:made|created|are)|شكون|من طور',q): return 'identity'
    if re.fullmatch(r'\s*(bonjour|salut|hello|aslema|salam|مرحبا)[ !?.]*',q): return 'hello'
    if refs(q) or any(x in q for x in ('alluco','profil','poids','dimension','catalogue','reference','barre','kg','mm','coulissant','compare','porte','vitrage','section','وزن','مقاس')): return 'search'
    return 'deny'
@st.cache_data(ttl=86400, max_entries=2000,show_spinner=False)
def page(code,n):
    if not re.fullmatch(r'[a-z]{4}',code): return ''
    url=f'https://online.anyflip.com/biyp/{code}/basic-html/page{n}.html'
    try:
        with requests.get(url,timeout=(4,8),allow_redirects=False,stream=True) as r:
            if r.status_code!=200:return ''
            data=bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data)>2000000:return ''
        soup=BeautifulSoup(data,'html.parser')
        return ' '.join(x.get_text(' ',strip=True) for x in soup.select('.text-container,.page-text,#page-text'))
    except requests.RequestException:return ''
@st.cache_data(ttl=3600,max_entries=16,show_spinner=False)
def pdf(name,data):
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        if doc.needs_pass: raise ValueError('PDF protégé')
        return [(name,i+1,p.get_text(sort=True)) for i,p in enumerate(doc)]
def search(q,rows):
    rs=refs(q); words=set(re.findall(r'\w+',norm(q)))-set('quel quelle est le la les de du des un une dans pour donne moi n7eb mta3 chnowa alluco'.split())
    found=[]
    for name,n,text in rows:
        if not text.strip():continue
        if rs and not any(hasref(text,r) for r in rs):continue
        score=20*sum(hasref(text,r) for r in rs)+sum(w in norm(name+' '+text) for w in words)
        if score:found.append((score,name,n,text))
    return sorted(found,key=lambda x:-x[0])[:3]
def contextual(q,previous):
    if not refs(q) and previous and re.search(r'\b(barres?|metres?|poids|dimensions?|longueur|w ken|et si)\b',norm(q)):
        return q+' '+previous
    return q

def calculate(q):
    t=norm(q).replace(',', '.')
    n=re.search(r'(\d+)\s*barres?\b',t)
    length=re.search(r'(\d+(?:\.\d+)?)\s*(?:metres?|m)\b(?!\s*/)',t)
    weight=re.search(r'(\d+(?:\.\d+)?)\s*kg\s*/\s*m\b',t)
    if n and length and weight:
        total=int(n[1])*float(length[1])*float(weight[1])
        return f'Poids total : {total:.3f} kg. Calcul : {n[1]} × {length[1]} m × {weight[1]} kg/m. Poids linéique fourni par vous, non vérifié dans le catalogue.'
    return None

def answer(q,rows):
    action=intent(q)
    if action=='identity':return IDENTITY
    if action=='hello':return 'Bonjour ! Aslema ! Comment puis-je vous aider sur les catalogues ALLUCO ?'
    if action=='deny':return 'Je réponds uniquement aux questions techniques autorisées sur les catalogues ALLUCO.'
    result=calculate(q)
    if result:return result
    found=search(q,rows)
    if not found:return 'Aucune donnée pertinente dans les pages indexées. Indexez le catalogue concerné ou importez un PDF autorisé. Aucune valeur inventée.'
    out=['Résultats documentaires (extraits à vérifier, pas une réponse générative) :']
    for _,name,n,text in found:
        text=' '.join(text.split()); pos=0
        for r in refs(q):
            m=re.search(r'(?<!\w)'+re.sub(r'(?<=\D)(?=\d)',r'\\s*',r)+r'(?!\w)',text,re.I)
            if m:pos=max(0,m.start()-65);break
        out.append(f'{name} — page PDF/numérique {n}\n{text[pos:pos+240]}')
    return '\n\n'.join(out)
def main():
    st.set_page_config(page_title='ALLUCO AI',layout='wide')
    st.markdown('<style>.block-container{max-width:1000px;padding-top:2rem}.stButton button{border-radius:10px}</style>',unsafe_allow_html=True)
    a,b=st.columns([1,5]);a.image(str(ROOT/'logo.png'),width=110);b.title('ALLUCO AI');b.caption('TECHNICAL INTELLIGENCE | Mohamed Mahdi Maatoug')
    for k,v in [('rows',{}),('memo',{}),('chat',[]),('context','')]:
        if k not in st.session_state:st.session_state[k]=v
    with st.sidebar:
        st.caption('Sans API IA externe • mémoire de session')
        uploads=st.file_uploader('PDF ALLUCO autorisés',type='pdf',accept_multiple_files=True)
        if st.button('Nouvelle conversation'):st.session_state.chat=[];st.session_state.context='';st.rerun()
    rows=[(name,n,t) for (name,n),t in st.session_state.rows.items()]
    for f in uploads or []:
        try:rows.extend(pdf(f.name,f.getvalue()))
        except Exception:st.warning('PDF illisible : '+f.name)
    chat,lib=st.tabs(['Assistant','Bibliothèque'])
    with lib:
        st.metric('Catalogues référencés',len(BOOKS));st.metric('Pages avec texte',sum(bool(t.strip()) for _,_,t in rows))
        book=st.selectbox('Catalogue',BOOKS,format_func=lambda b:b['title'])
        start=st.number_input('Première page',1,book['pages'],1,key='s'+book['code']);end=st.number_input('Dernière page',int(start),book['pages'],min(int(start)+19,book['pages']),key='e'+book['code'])
        if st.button('Indexer'):
            if end-start>=50:st.warning('Maximum 50 pages par lot.')
            else:
                ns=list(range(int(start),int(end)+1))
                with st.spinner('Lecture des pages accessibles…'):
                    with ThreadPoolExecutor(max_workers=5) as pool: texts=list(pool.map(lambda n:page(book['code'],n),ns))
                for n,t in zip(ns,texts):
                    if t:st.session_state.rows[(book['title'],n)]=t
                st.session_state.memo.clear()
                st.write(f'{sum(bool(t) for t in texts)} / {len(ns)} pages lisibles.');st.caption('Les nouvelles pages seront disponibles à la prochaine interaction.')
        for b in BOOKS:st.caption(f"{b['title']} — {b['pages']} pages annoncées")
    with chat:
        for role,msg in st.session_state.chat:
            with st.chat_message(role):st.text(msg)
        q=st.chat_input('Votre question technique')
        if q:
            effective=contextual(q,st.session_state.context) if intent(q)!='deny' else q
            if intent(q)=='search' and refs(q):st.session_state.context=' '.join(refs(q))
            key=(norm(effective).strip(),hashlib.sha256(repr(rows).encode()).hexdigest())
            memo=st.session_state.memo; hit=key in memo
            result=memo[key] if hit else answer(effective,rows)
            if len(memo)>=200:memo.clear()
            memo[key]=result
            st.session_state.chat.extend([('user',q),('assistant',result)])
            with st.chat_message('user'):st.text(q)
            with st.chat_message('assistant'):
                if hit:st.caption('Réponse depuis la mémoire')
                st.text(result)
if __name__=='__main__':main()
