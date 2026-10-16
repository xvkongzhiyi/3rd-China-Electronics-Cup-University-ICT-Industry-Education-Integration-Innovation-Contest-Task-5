"""Download only original-source review inputs (never prediction files)."""
import json,os
from pathlib import Path
import paramiko

out=Path(__file__).resolve().parents[1]/'artifacts/quality-eval-v1'
inventory=json.loads((out/'source-inventory.json').read_text(encoding='utf-8'))
chosen={'t20260710_26912558':[0],'t20260804_27071703':[2],
 't20260804_27071783':[2,4],'t20260609_26716825':[1],
 't20260804_27068150':[1],'t20260603_26681728':[2,3],
 't20260601_26667066':[7,8],'t20260706_26881757':[0,1,2],
 't20260806_27088818':[1],'t20260702_26859651':[1]}
client=paramiko.SSHClient();client.load_system_host_keys();client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect(os.environ['ICT_SSH_HOST'],port=int(os.getenv('ICT_SSH_PORT','22')),
               username=os.getenv('ICT_SSH_USER','root'),password=os.environ['ICT_SSH_PASSWORD'],timeout=25)
try:
 sftp=client.open_sftp()
 for uid,indices in chosen.items():
  folder=out/'source-texts'/uid;folder.mkdir(parents=True,exist_ok=True)
  for i in indices:
   sftp.get(f'/root/ict-plan01/backend/artifacts/quality-eval-v1/sources/{uid}/{i}.txt',str(folder/f'{i}.txt'))
 print('downloaded original native source texts')
finally:client.close()
