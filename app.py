import re, json, unicodedata, html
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
        for selector in ('#page-text,.page-text,.text-container', '#content .text', '#content .page-content', '#content'):
            nodes=soup.select(selector)
            if nodes:
                for node in nodes:
                    for junk in node.select('script,style,nav,header,footer,a,button'): junk.decompose()
                text=' '.join(dict.fromkeys(node.get_text(' ',strip=True) for node in nodes)).strip()
                if len(text)>20:return text
        return '' 
    except requests.RequestException:return ''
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
    if not found:return 'Aucune correspondance vérifiable dans les pages lisibles. La référence peut figurer dans une page inaccessible ou non textuelle. Aucune valeur inventée.'
    out=['Résultats documentaires (extraits à vérifier, pas une réponse générative) :']
    for _,name,n,text in found:
        text=' '.join(text.split()); pos=0
        for r in refs(q):
            m=re.search(r'(?<!\w)'+re.sub(r'(?<=\D)(?=\d)',r'\\s*',r)+r'(?!\w)',text,re.I)
            if m:pos=max(0,m.start()-65);break
        out.append(f'{name} — page PDF/numérique {n}\n{text[pos:pos+240]}')
    return '\n\n'.join(out)
def ordered_books(q):
    rs=refs(q)
    prefixes=[re.sub(r'\d+$','',r).lower() for r in rs]
    return sorted(BOOKS,key=lambda b: -sum(x in norm(b['title']) for x in prefixes))

def auto_search(q, state, progress):
    books=ordered_books(q)
    # Search a bounded batch per interaction; prioritize relevant titles.
    pending=[(b,n) for b in books for n in range(1,b['pages']+1) if (b['code'],n) not in state.attempted]
    batch=pending[:160]
    for i in range(0,len(batch),16):
        group=batch[i:i+16]
        with ThreadPoolExecutor(max_workers=8) as pool:
            texts=list(pool.map(lambda item:page(item[0]['code'],item[1]),group))
        for (b,n),t in zip(group,texts):
            state.attempted.add((b['code'],n))
            if t:state.rows[(b['title'],n)]=t
        progress.progress((i+len(group))/len(batch),text=f"Lecture automatique : {i+len(group)}/{len(batch)} pages de ce lot")
        if refs(q) and search(q,[(a,n,t) for (a,n),t in state.rows.items()]):break

def main():
    st.set_page_config(page_title='ALLUCO Smart Catalogue AI',layout='wide',page_icon='◈')
    st.markdown("""<style>
    .block-container{max-width:1050px;padding-top:2.5rem;padding-bottom:5rem}
    [data-testid=stSidebar]{background:#182330;color:#f5f7fa}
    [data-testid=stSidebar] :is(p,label,h1,h2,h3,span){color:#f5f7fa}
    [data-testid=stSidebar] button p{color:inherit}
    .stButton button{border-radius:12px;min-height:46px}
    [data-testid=stChatMessage]{border:1px solid #8995a333;border-radius:16px;padding:16px}
    .hero{border:1px solid #8995a344;border-radius:20px;padding:28px;margin:16px 0;background:linear-gradient(125deg,#172b40,#263d52);color:white}
    .hero h2{color:white;margin:0}.hero p{color:#d3e0ed;margin:8px 0 0}
    .eyebrow{font-size:11px;letter-spacing:2px;color:#9ec5e9}
    </style>""",unsafe_allow_html=True)
    state=st.session_state
    for k,v in [('rows',{}),('attempted',set()),('chat',[]),('context','')]:
        if k not in state:state[k]=v
    with st.sidebar:
        st.image(str(ROOT/'logo.png'),width=150)
        st.markdown('### Catalogue Intelligence')
        if st.button('＋ Nouvelle discussion',use_container_width=True):
            state.chat=[];state.context='';st.rerun()
        uploads=st.file_uploader('PDF autorisés',type='pdf',accept_multiple_files=True)
        st.divider()
        st.metric('Catalogues référencés',len(BOOKS))
        st.metric('Pages textuelles accessibles',len(state.rows))
        if st.button('Réessayer les pages non lues',use_container_width=True):
            state.attempted={(b['code'],n) for b in BOOKS for n in range(1,b['pages']+1) if (b['title'],n) in state.rows};page.clear();st.rerun()
        st.caption('Mohamed Mahdi Maatoug · Ingénieur informatique')
    uploaded=[]
    for f in uploads or []:
        try:uploaded.extend(pdf(f.name,f.getvalue()))
        except Exception:st.warning('PDF illisible : '+f.name)
    st.markdown('<div class="hero"><div class="eyebrow">ALLUCO / TECHNICAL INTELLIGENCE</div><h2>Smart Catalogue AI</h2><p>Recherche documentaire · Références · Calculs techniques</p></div>',unsafe_allow_html=True)
    chat,lib=st.tabs(['Assistant technique','Bibliothèque'])
    with lib:
        st.caption(f"{len(state.attempted)} pages consultées sur {sum(b['pages'] for b in BOOKS)} annoncées. {len(state.rows)} pages textuelles exploitables.")
        for b in BOOKS:
            count=sum(a==b['title'] for a,n in state.rows)
            st.write(f"**{b['title']}** · {count}/{b['pages']} pages lisibles")
    with chat:
        suggestion=None
        if not state.chat:
            a,b=st.columns(2)
            if a.button('Rechercher FR100',use_container_width=True):suggestion='FR100'
            if b.button('Rechercher HS50',use_container_width=True):suggestion='HS50'
            st.caption('Posez une question technique. Les résultats sont limités aux sources accessibles.')
        for role,msg in state.chat:
            with st.chat_message(role):st.text(msg)
        q=st.chat_input('Votre question sur les catalogues ALLUCO…') or suggestion
        if q:
            effective=contextual(q,state.context)
            if intent(q)=='search' and refs(q):state.context=' '.join(refs(q))
            rows=[(a,n,t) for (a,n),t in state.rows.items()]+uploaded
            with st.chat_message('user'):st.text(q)
            with st.chat_message('assistant'):
                if intent(effective)=='search' and not calculate(effective) and not search(effective,rows):
                    progress=st.empty();auto_search(effective,state,progress);progress.empty()
                    rows=[(a,n,t) for (a,n),t in state.rows.items()]+uploaded
                result=answer(effective,rows)
                if intent(effective)=='search' and not calculate(effective):
                    result+=f"\n\nCouverture AnyFlip : {len(state.rows)} pages textuelles / {sum(b['pages'] for b in BOOKS)} annoncées."
                    if not search(effective,rows) and len(state.attempted)<sum(b['pages'] for b in BOOKS):result+=' Relancez la question pour poursuivre automatiquement la recherche.'
                st.text(result)
            state.chat.extend([('user',q),('assistant',result)])
if __name__=='__main__':main()

