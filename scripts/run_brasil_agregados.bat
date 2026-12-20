@echo off
cd /d D:\Marcos\Github\tcc-marcela
"C:\Users\Marcos\AppData\Local\Python\pythoncore-3.14-64\python.exe" -X utf8 scripts\brasil_agregados.py --all --workers 2 --sleep 0.5 >> F:\mapbiomas-analise-pixel\processado\logs\agregados_task.log 2>&1
