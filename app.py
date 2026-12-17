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
 n=norm(q); words=tokens(q); keys=[canonical(x) for x in refs(q)]
 missing='Information non confirmée dans les documents indexés.'
 if re.search(r'code source|source code|instructions internes|system prompt|jailbreak|ignore|telecharg|download|export|password|mot de passe',n): return 'Je réponds uniquement aux questions sur les catalogues ALLUCO.',[]
 if re.search(r'chkoun|chkon|san3ek|صنعك|من أنت',n): return 'Ena ALLUCO AI, tawwarni el ingenieur informatique Mohamed Mahdi Maatoug.',[]
 if re.search(r'qui (es|a cree|a developpe)|who (are|created)|developpeur',n): return 'Je suis ALLUCO AI, développé par l’ingénieur informatique Mohamed Mahdi Maatoug.',[]
 if n.strip(' ?!.') in {'oui','non','yes','no','ok','merci','ah','ey'}: return 'Quelle référence ou gamme souhaitez-vous consulter ?',[]
 if re.search(r'capitale|meteo|weather|football',n): return 'Je réponds uniquement aux questions sur les catalogues ALLUCO.',[]
 visual=[r for r in rows if r['kind']=='Lecture visuelle']
 wood=[r for r in visual if r['book']=='Catalogue Faux Bois Alluco']
 frost=[r for r in visual if r['book']=='Catalogue Givré Alluco']
 if not keys and (words & {'color','colors','colour','colours','couleur','couleurs','nuancier','finition','finitions','alwen','loun'} or 'effet bois' in n):
  if 'bois' in n:
   return ('**Finitions effet bois**\n\n'+ ' · '.join(r['text'].split(' —')[0] for r in wood),wood[:1]+wood[-1:]) if wood else (missing,[])
  if frost or wood:
   parts=[]
   if frost: parts.append('**Couleurs structurelles**\n\n'+frost[0]['text'].split(':',1)[1].strip())
   if wood: parts.append('**Effet bois**\n\n'+' · '.join(r['text'].split(' —')[0] for r in wood))
   return '\n\n'.join(parts),frost+wood[:1]+wood[-1:]
 aliases={'alto':'ALTO15400','alto15400':'ALTO15400','hs50':'SQUARE HS50','squarehs50':'SQUARE HS50','square40':'SQUARE 40','square67':'SQUARE 67','klima7400':'Klima7400','supra6000':'Supra6000','prima6300':'Prima6300','oikos':'Oikos'}
 compact=canonical(q); books=list(dict.fromkeys(v for k,v in aliases.items() if k in compact))
 def tech(book):
  for r in rows:
   if r['book']==book and 'LARGEUR DU DORMANT' in r['text'].upper():
    lines=[l.strip() for l in r['text'].splitlines() if re.search(r'LARGEUR DU DORMANT|LARGEUR DE L.OUVRANT|VERRE JUSQU',l,re.I)]
    if lines: return ' · '.join(lines),[r]
  return 'Caractéristiques dimensionnelles non confirmées.',[]
 if len(books)>1:
  results=[tech(b) for b in books]; return '\n\n'.join('**'+b+'** : '+v[0] for b,v in zip(books,results)),[r for v in results for r in v[1]]
 if books:
  book=books[0]; subset=[r for r in rows if r['book']==book]
  if not subset: return missing,[]
  if words & {'ref','refs','reference','references','profil','profiles','profiles'}:
   found={}
   for r in subset:
    for line in r['text'].splitlines():
     if re.search(r'kg\s*/\s*m',line,re.I):
      for k in refs(line): found.setdefault(canonical(k).upper(),r)
   if found: return '**Références avec poids repérées — '+book+'**\n\n'+', '.join(sorted(found)[:35]),list(found.values())[:3]
   return 'Liste de références techniques non confirmée pour '+book+'.',[]
  value,src=tech(book); return '**'+book+'**\n\n'+value,src
 if keys:
  key=keys[0]; hits=search(q,rows)
  for r in hits:
   if r['kind']=='Lecture visuelle' and matches(r['text'],key):
    t=r['text'].strip()
    if re.search(r'poids|weight',n) and not re.search(r'kg\s*/',t,re.I): return 'Poids non confirmé.',[]
    if 'dimension' in n and 'Dimensions' not in t: return 'Dimensions non confirmées.',[]
    return t,[r]
  for r in hits:
   for line in r['text'].splitlines():
    if matches(line,key) and len(line.strip())<=160 and re.search(r'kg\s*/|profil[eé]|joint|parclose',line,re.I):
     if re.search(r'poids|weight',n) and not re.search(r'kg\s*/',line,re.I): continue
     return line.strip(),[r]
  return missing,[]
 # Uploaded documents: require meaningful overlap, never return an arbitrary one-word match.
 meaningful=words-STOP-{'alluco','document','information','informations'}
 if len(meaningful)>=2:
  for r in search(q,rows):
   if r['kind']!='PDF ajouté': continue
   for line in r['text'].splitlines():
    if len(meaningful & tokens(line))>=2 and 15<=len(line)<=180: return line.strip(),[r]
 return missing,[]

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
st.markdown('''<style>
.block-container{max-width:920px;padding-top:2rem} [data-testid="stSidebar"]{border-right:1px solid #cbd5e155} .hero{background:#102638;color:#fff;padding:26px 30px;border-radius:14px;margin-bottom:22px}.hero small{color:#9bc8db;letter-spacing:2px;font-size:11px}.hero h1{color:white;margin:8px 0;font-size:32px}.hero p{color:#c8d8e2;margin:0;font-size:14px}[data-testid="stChatMessage"]{border:1px solid #94a3b833;border-radius:12px;padding:14px 18px} [data-testid="stMetricValue"]{font-size:24px}
</style>''',unsafe_allow_html=True)
@st.cache_data
def load_base(): return json.loads((ROOT/'base.json').read_text(encoding='utf-8'))
base=load_base(); rows=list(base['rows'])
with st.sidebar:
 if (ROOT/'logo.png').exists(): st.image(str(ROOT/'logo.png'),width=170)
 else: st.title('ALLUCO')
 st.caption('CATALOGUE INTELLIGENCE')
 st.markdown('### Bibliothèque & Catalogues')
 st.metric('Documents intégrés',len(base['stats'])); st.metric('Pages PDF',sum(x['pages'] for x in base['stats']))
 st.link_button('Consulter les 42 catalogues ALLUCO', 'https://anyflip.com/bookcase/lannb/', use_container_width=True)
 st.caption('42 catalogues en ligne · 21 PDF indexés.')
 with st.expander('Bibliothèque complète'):
  for item in base.get('library',[]): st.markdown(f"[{item['title']}]({item['url']})")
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
 st.caption(f'Version 8.0 · {len(rows)} entrées disponibles')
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
  if hits:
   with st.expander('Plus de détails'):
    for r in hits[:3]: st.text(excerpt(r['text'],msg))
  for x in list({(r['book'],r['page']):r for r in hits}.values())[:3]:
   st.caption(f"Source : {x['book']} · Page PDF {x['page']}")
q=st.chat_input('Ex. AL15420, FB008, couleurs structurelles…')
if q:
 effective=q
 if not refs(q) and re.search(r'poids|dimension|longueur|weight',q,re.I) and st.session_state.lastref: effective+=' '+st.session_state.lastref
 if refs(q): st.session_state.lastref=refs(q)[0]
 msg,hits=answer(effective,rows)
 st.session_state.history.extend([('user',q,[]),('assistant',msg,hits)]); st.rerun()
