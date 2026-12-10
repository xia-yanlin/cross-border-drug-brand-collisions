"""Create a tiny fictitious SQLite index for software tests, not study estimates."""
from pathlib import Path
import argparse
import json
import sqlite3
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from open_verifier.sqlite_resolver import key

def make(path):
    path=Path(path)
    if path.exists():raise FileExistsError('Use a new demo database filename')
    path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as db:
        db.executescript('''
        CREATE TABLE product(entity INTEGER PRIMARY KEY,market TEXT,payload BLOB);
        CREATE TABLE alias(alias TEXT,entity INTEGER);
        CREATE TABLE collision(scope TEXT,brand TEXT,a TEXT,b TEXT,payload TEXT);
        CREATE TABLE alert_alias(alias TEXT,scope TEXT,brand TEXT);
        ''')
        records=[('DEMO-COLLISION','US','ALPHA',True),('DEMO-COLLISION','CA','BETA',True),
                 ('DEMO-MULTI','US','ALPHA',True),('DEMO-MULTI','US','BETA',True),
                 ('DEMO-UNCERTAIN','US','UNRESOLVED',False)]
        for eid,(brand,market,ingredient,complete) in enumerate(records,1):
            p={'entity_id':eid,'market':market,'brand_name':brand,'source_record':{'synthetic':True},
               'official_ids':[f'DEMO-{eid}'],'matching_ids':[f'DEMO-{eid}'],
               'official_portal':'https://example.invalid/synthetic-fixture',
               'raw_ingredients':[ingredient],'formula_keys':[f'DEMO:{ingredient}'],
               'formula_complete':complete,'active_moiety_coding':[],
               'dosage_form':['synthetic tablet'],'strength':['synthetic unit'],'routes':['synthetic route'],
               'atc_codes':[],'holder_or_labeler':'Fictitious test fixture',
               'ingredients':[{'raw':ingredient,'standard_name':ingredient,'name':ingredient,'formula_key':f'DEMO:{ingredient}'}]}
            db.execute('INSERT INTO product VALUES(?,?,?)',(eid,market,zlib.compress(json.dumps(p).encode())))
            db.execute('INSERT INTO alias VALUES(?,?)',(key(brand),eid))
        name=key('DEMO-COLLISION')
        alert={'scope':'strict','brand':name,'markets':['CA','US'],'qc':{'status':'SYNTHETIC'}}
        db.execute('INSERT INTO collision VALUES(?,?,?,?,?)',('strict',name,'CA','US',json.dumps(alert)))
        db.execute('INSERT INTO alert_alias VALUES(?,?,?)',(name,'strict',name))
    db.close()
    return path

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path)
    print(make(p.parse_args().output))
