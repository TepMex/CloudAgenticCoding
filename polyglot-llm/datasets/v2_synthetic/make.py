import json,random,itertools,hashlib
from pathlib import Path
r=random.Random(732)
L=['ru','zh','en']
def tri(*x):return dict(zip(L,x,strict=True))
def write(name,rows):
 for i,x in enumerate(rows):
  x.update(sample_id=f'{name}-{i:04}',source='original_synthetic_v2',semantic_id=x.get('semantic_id',f'{name}-{i:04}'))
  x.setdefault('group_id',x['semantic_id'])
 print(name,len(rows))
 Path(name+'.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf8')
def split(i):return ['train','validation','holdout','holdout','holdout'][i%5]
lines=Path('lex.txt').read_text(encoding='utf8').splitlines()
lex=[]
for cat,a,b,c in zip(*[iter(lines)]*4,strict=True):
 for ru,zh,en in zip(a.split(),b.split(),c.split(),strict=True):
  gold=tri(*[v.replace('_',' ') for v in (ru,zh,en)])
  lex.append(dict(category=cat,concept_id=en,gold=gold,pos={'adj':'ADJ','verb':'VERB','number':'NUM'}.get(cat,'NOUN'),prompts=tri('Переведи одним словом или выражением на {target} слово «'+gold['ru']+'».','请把“'+zh+'”翻译成{target}，只写译文。','Translate “'+gold['en']+'” into {target}. Give only the translation.')))
r.shuffle(lex)
for i,x in enumerate(lex):x.update(split=split(i),group_id=x['concept_id'])
write('E09_translation',lex)
roles=[s.split() for s in """учитель учителя 老师 teacher
врач врача 医生 doctor
художник художника 画家 painter
повар повара 厨师 cook
актёр актёра 演员 actor
инженер инженера 工程师 engineer
сосед соседа 邻居 neighbor
студент студента 大学生 student
водитель водителя 司机 driver
писатель писателя 作家 writer
журналист журналиста 记者 journalist
музыкант музыканта 音乐家 musician
фотограф фотографа 摄影师 photographer
фермер фермера 农民 farmer
моряк моряка 水手 sailor
портной портного 裁缝 tailor
пилот пилота 飞行员 pilot
переводчик переводчика 翻译员 translator
продавец продавца 售货员 salesperson
садовник садовника 园丁 gardener""".splitlines()]
verbs=[s.split() for s in """заметил 注意到 noticed notice
пригласил 邀请 invited invite
узнал 认出 recognized recognize
нашёл 找到 found find
увидел 看见 saw see
поздравил 祝贺 congratulated congratulate
сфотографировал 拍摄 photographed photograph
встретил 遇到 met meet
поддержал 支持 supported support
убедил 说服 persuaded persuade""".splitlines()]
pairs=list(itertools.combinations(roles,2));r.shuffle(pairs)
rows=[];msgs=[];zhrows=[]
for i,(a,b) in enumerate(pairs):
 g='pair'+str(i)
 for v in r.sample(verbs,4):
  for j,(s,o) in enumerate([(a,b),(b,a)]):
   for neg in [False,True]:
    text=tri(s[0].capitalize()+(' не ' if neg else ' ')+v[0]+' '+o[1]+'.',s[2]+('没有'+v[1] if neg else v[1]+'了')+o[2]+'。','The '+s[3]+' '+('did not '+v[3] if neg else v[2])+' the '+o[3]+'.')
    rows.append(dict(group_id=g,split=split(i),text=text,reverse=j,negative=neg,verb=v[3],subject=s[3],object=o[3],template_id='SVO'))
write('E11_E19_parallel',rows)
places='图书馆 博物馆 公园 学校 医院 书店 银行 车站 机场 饭店 超市 剧院 市场 工厂 体育馆 邮局'.split()
things='雨伞 书包 地图 钥匙 眼镜 帽子 手表 相机 水杯 手机 词典 围巾 钱包 照片 手套 外套'.split()
comb=list(itertools.product(places,things));r.shuffle(comb)
for i,(p,t) in enumerate(comb):
 q=r.choice([x for x in places if x!=p]);u=r.choice([x for x in things if x!=t])
 a,b=r.sample(roles,2);a,b=a[2],b[2]
 delay=r.randrange(2);reason,effect=r.choice([('下大雨','道路积水'),('下大雪','路面结冰'),('有大雾','能见度很低')])
 day,late=('周三','周四') if delay else ('周六','周日')
 txt=f'{day}，{a}和{b}原定分别前往{p}和{q}。由于{reason}，{effect}，两人只好把行程推迟到{late}。出发前，{a}发现自己忘了带{t}，于是回家去取。与此同时，{b}已经带着{u}到达了目的地。'
 qa=[[f'{a}原计划去哪里？',p],[f'{b}去了哪里？',q],['他们改到哪天出发？',late],['谁回家取东西了？',a],[f'{a}忘了带什么？',t],[f'{b}带了什么？',u],['天气怎么样？',reason]]
 zhrows.append(dict(split=split(i),text=txt,qa=qa,template_id='delayed_trip',level='unrated'))
write('E13_zh',zhrows)
for i in range(1200):
 a,b=r.sample(roles,2);age=r.randrange(22,58);delta=r.randrange(2,15);j,k=r.sample(range(5),2)
 cities=list(zip('Омске Москве Туле Томске Пекине'.split(),'鄂木斯克 莫斯科 图拉 托木斯克 北京'.split(),'Omsk Moscow Tula Tomsk Beijing'.split()))
 p,q=cities[j],cities[k]
 text=tri(f'{a[0].capitalize()} живёт в {p[0]}, а {b[0]} в {q[0]}. Возраст второго — {age}. Первый старше на {delta}.',f'{a[2]}住在{p[1]}，{b[2]}住在{q[1]}。后者今年{age}岁，前者比后者大{delta}岁。',f'The {a[3]} lives in {p[2]} and the {b[3]} lives in {q[2]}. The latter is {age} years old. The former is {delta} years older.')
 msgs.append(dict(split=split(i),text=text,template_id='city_age',qa=[dict(q=tri(f'Где живёт {a[0]}?',f'{a[2]}住在哪里？',f'Where does the {a[3]} live?'),gold=tri(*p)),dict(q=tri(f'Сколько лет тому, кто живёт в {p[0]}?',f'住在{p[1]}的人多少岁？',f'How old is the person in {p[2]}?'),gold=age+delta)]))
write('E02_messages',msgs)
rows=[]
while len(rows)<1800:
 x=r.randint(10,999);start=x;states=[];ops=[]
 for _ in range(r.choice([4,6,8])):
  op=r.choice('+-*/');n=r.randint(2,9)
  if op=='/' and x%n:op='+'
  if op=='-' and n>=x:op='+'
  if op=='*' and x>500:op='-'
  ops.append([op,n]);x={'+':x+n,'-':x-n,'*':x*n,'/':x//n}[op];states.append(x)
 rows.append(dict(split=split(len(rows)),start=start,ops=ops,states=states,answer=x,template_id='integer_program'))
write('E02_steps',rows)
idx={x['concept_id']:x for x in lex}
rows=[]
for line in Path('clues.txt').read_text(encoding='utf8').splitlines():
 k,*v=line.split('|');x=idx[k];rows.append(dict(concept_id=k,group_id=k,split=x['split'],gold=x['gold'],prompts=tri(*v)))
write('E09_cloze',rows)
rows=[]
for x in msgs:
 rows.append(dict(group_id=x['group_id'],split=x['split'],template_id='story',prompts=tri(*[a+b for a,b in zip(x['text'].values(),[' Продолжи рассказ об их первой встрече.','请继续讲述他们第一次见面的故事。',' Continue the story of their first meeting.'])])))
write('E08_stories',rows)
