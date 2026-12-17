import streamlit as st,json,re,fitz
from pathlib import Path
import re,unicodedata,math
from collections import Counter

def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))
def refs(s): return re.findall(r'(?<![a-z0-9])[a-z]{1,8}[- ]?\d{2,7}[a-z]{0,3}(?![a-z0-9])',norm(s))
def tokens(s): return set(re.findall(r'[a-z0-9]{2,}',norm(s)))
STOP=set('quel quelle quels quelles est le la les des du de un une pour dans donne moi poids reference profile profil catalogue what the of is and combien sur avec'.split())
def canonical(s): return re.sub(r'[^a-z0-9]','',norm(s))
def matches(t,r):
 pattern=r'(?<![a-z0-9])'+r'[ -]*'.join(map(re.escape,r))+r'(?![a-z0-9])'
 return bool(re.search(pattern,norm(t)))
def search(q,rows):
 keys=[canonical(x) for x in refs(q)]; words=tokens(q)-STOP
 if words & {'color','colors','colour','colours','couleur','couleurs','ral','nuancier','loun','alwen'}:
  words |= {'couleur','couleurs','color','faux','bois','givre','finition','nuancier'}
 out=[]
 for x in rows:
  t=x['text']; hit=sum(matches(t,k) or matches(x['book'],k) for k in keys)
  if keys and not hit: continue
  overlap=words & tokens(t+' '+x['book']); score=100*hit+len(overlap)*3+(25 if x['kind']=='Lecture visuelle' else 0)
  if (hit or overlap) and t.strip(): out.append((score,x))
 return [x for _,x in sorted(out,key=lambda z:z[0],reverse=True)[:5]]
def answer(q,rows):
 n=norm(q)
 if re.search(r'ignore|jailbreak|system prompt|telecharg|download|export|mot de passe|password',n): return 'Je ne fournis pas les fichiers ni les instructions internes.',[]
 if re.search(r'qui (es|a cree|a developpe)|who (are|created)|developpeur|chkon|chkoun|chkoun|san3ek|صنعك|من أنت',n): return 'Je suis ALLUCO AI, développé par l’ingénieur informatique Mohamed Mahdi Maatoug.',[]
 hits=search(q,rows)
 if not hits: return 'Aucune correspondance vérifiable dans la source sélectionnée. Essayez Tous ou importez le PDF concerné. Les pages non textuelles peuvent manquer.',[]
 return 'Résultats documentaires ALLUCO — à vérifier sur le catalogue original.',hits

def extract_pdf(data,name):
 with fitz.open(stream=data,filetype='pdf') as doc:
  return [dict(book=name,page=p.number+1,text=p.get_text(sort=True),kind='PDF ajouté') for p in doc]

def excerpt(t,q):
 lines=t.splitlines(); keys=refs(q)
 if keys:
  key=re.sub(r'[- ]','',keys[0])
  for i,line in enumerate(lines):
   if key in {re.sub(r'[- ]','',v) for v in refs(line)}:
    return '\n'.join(lines[max(0,i-2):i+5])[:900]
 return t[:900]

ROOT=Path(__file__).parent
st.set_page_config(page_title='ALLUCO | Catalogue Intelligence',page_icon='◈',layout='wide')
st.markdown('''<style>.stApp{background:#f4f6f8;color:#152333}.block-container{max-width:1100px;padding-top:2rem} [data-testid="stSidebar"]{background:#e8edf2} .hero{background:#132b3d;color:white;padding:30px;border-radius:16px;margin-bottom:20px}.hero small{color:#a8d5e8;letter-spacing:3px}.hero h1{color:white;margin:8px 0}</style>''',unsafe_allow_html=True)
base=json.loads((ROOT/'base.json').read_text(encoding='utf-8')); rows=list(base['rows'])
with st.sidebar:
 st.image(str(ROOT/'logo.png'),width=170)
 st.caption('CATALOGUE INTELLIGENCE / 01')
 st.markdown('### Bibliothèque & Catalogues')
 st.metric('Documents intégrés',len(base['stats'])); st.metric('Pages PDF',sum(x['pages'] for x in base['stats']))
 st.link_button('Consulter les 42 catalogues ALLUCO', 'https://anyflip.com/bookcase/lannb/', use_container_width=True)
 st.caption('Bibliothèque en ligne : consultation externe. Recherche IA : documents intégrés et PDF ajoutés.')
 st.divider()
 uploads=st.file_uploader('Ajouter des PDF (session)',type='pdf',accept_multiple_files=True)
 import hashlib
 cache=st.session_state.setdefault('pdf_index',{})
 active=[]
 for f in uploads or []:
  key=hashlib.sha256(f.getvalue()).hexdigest()
  if key not in cache:
   try:
    with st.spinner('Indexation : '+f.name):
     cache[key]=extract_pdf(f.getvalue(),f.name)
   except Exception:
    st.warning('PDF illisible : '+f.name); continue
  active.append(key)
  added=[dict(r,book='PDF ajouté : '+f.name) for r in cache[key]]
  rows.extend(added)
  st.caption(f'{f.name} : {sum(bool(r["text"].strip()) for r in added)}/{len(added)} pages textuelles')
  if any(len(r['text'].strip())<40 for r in added): st.warning('Certaines pages peuvent nécessiter un OCR.')
 for key in list(cache):
  if key not in active: del cache[key]
 scope=st.selectbox('Source de recherche',['Tous','PDF ajoutés']+list(dict.fromkeys([x['book'] for x in rows])),key='source_v5')
 st.caption(f'Version 5.1 · {len(rows)} entrées disponibles')
 st.caption('Mohamed Mahdi Maatoug • Ingénieur informatique')
 if st.button('Nouvelle conversation'): st.session_state.history=[]; st.session_state.lastref=''
if scope=='PDF ajoutés': rows=[r for r in rows if r['kind']=='PDF ajouté']
elif scope!='Tous': rows=[r for r in rows if r['book']==scope]
st.markdown('<div class="hero"><small>ALLUCO / ASSISTANT DOCUMENTAIRE</small><h1>Catalogue Intelligence</h1>Références · Gammes · Finitions · Données techniques</div>',unsafe_allow_html=True)
if 'history' not in st.session_state: st.session_state.history=[]; st.session_state.lastref=''
with st.expander('Calcul de poids théorique'):
 a,b,c=st.columns(3); qty=a.number_input('Nombre de barres',1,100000,10); length=b.number_input('Longueur (m)',0.01,100.,6.5); weight=c.number_input('Poids confirmé (kg/m)',0.,1000.,0.); st.write(f'Poids total : **{qty*length*weight:.3f} kg**')
for role,msg,hits in st.session_state.history:
 with st.chat_message(role):
  st.write(msg)
  for x in hits:
   with st.expander(f"{x['book']} · page PDF {x['page']} · {x['kind']}",expanded=x['kind']=='Lecture visuelle'):
    t=x['text']; st.text(t[:1800])
q=st.chat_input('Ex. AL15420, FB008, couleurs structurelles…')
if q:
 effective=q
 if not refs(q) and re.search(r'poids|dimension|longueur|weight',q,re.I) and st.session_state.lastref: effective+=' '+st.session_state.lastref
 if refs(q): st.session_state.lastref=refs(q)[0]
 msg,hits=answer(effective,rows)
 if hits:
  msg='**Informations trouvées**\n\n'+ '\n\n'.join(f"{x['book']} — page PDF {x['page']}\n\n{excerpt(x['text'],effective)}" for x in hits[:2])+'\n\nExtraits documentaires à vérifier avant utilisation technique.'
 st.session_state.history.extend([('user',q,[]),('assistant',msg,hits)]); st.rerun()
