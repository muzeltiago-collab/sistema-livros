# Sistema de Venda e Estoque de Livros

Versão simplificada para publicação (Flask + SQLite).

## Publicar no Render

1. Crie um novo **Web Service** no Render
2. Conecte este repositório
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT`
5. Adicione um **Disk** (persistente) montado em `/app` para o banco SQLite não sumir

## Login padrão
- admin / admin
- vendedor / 123
