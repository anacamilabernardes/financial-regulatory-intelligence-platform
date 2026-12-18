# Financial Regulatory Intelligence Platform
## Guia de desenvolvimento em 15 etapas

**Objetivo.** Construir um portfólio em que um analista consiga identificar o banco, o mês e o valor de uma inconsistência e reproduzir o cálculo até a origem. Em paralelo, criar uma fila de transações atípicas. Uma divergência contábil e um alerta comportamental têm causas e métodos de validação distintos.

**Escolha o percurso.** Para desenvolver por conta própria, comece com os arquivos em `sql/` e deixe `reference/` fechado. Para estudar um exemplo funcional, rode a solução de referência na etapa 2. As etapas 1–7 têm código de apoio. As etapas 8–15 são entregas propostas para você construir. Não há implantação na AWS nem relatório .pbix pronto.

### 1 · Prepare o ambiente

Extraia o ZIP do projeto. Abra no VS Code a pasta que contém README.md. Use Python 3.12. No terminal PowerShell do Windows, execute:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python inspect_data.py sample
```

Se a ativação estiver bloqueada, substitua `python` por `.\.venv\Scripts\python.exe` nos comandos. No macOS/Linux, use `python3.12 -m venv .venv` e `source .venv/bin/activate` antes da instalação. A instalação inicial exige internet. A análise usa recursos locais.

**Conferência.** Em janeiro de 2022, a amostra tem 2.086 linhas brutas, uma cópia excedente e uma conta sem cadastro. Abra `docs/DATA.md` antes de modelar. Os números monetários estão em centavos de dólar.

### 2 · Rode a referência ou abra seu primeiro exercício

```bash
python pipeline.py sample build/demo
python baseline.py build/demo sample
python -m unittest discover -s tests -v
```

Abra `build/demo/summary.json`. Compare com `docs/results/demo/`. O teste usa também uma segunda semente e verifica a rejeição de um arquivo alterado. O fluxo padrão usa `reference/`. Para executar a sua versão, indique `--models sql`. Os arquivos em `sql/` são incompletos por design. Use outro diretório de saída depois de uma falha que deixou building.duckdb.

### 3 · Explore o Bronze

A pasta `sample/` representa a entrada imutável. As 48 pastas de transações estão particionadas pelo mês. Crie `explore.py` com o exemplo a seguir e rode `python explore.py` na raiz.

```python
import duckdb
db = duckdb.connect()
print(db.sql("""
SELECT month, direction, count(*) AS events, sum(amount_cents) AS cents
FROM read_parquet('sample/transactions/month=*/part.parquet', hive_partitioning=true)
WHERE month='2022-01'
GROUP BY 1,2 ORDER BY 2
"""))
```

Compare EXPLAIN ANALYZE com e sem o filtro de mês. Registre arquivos lidos e linhas processadas. Não interprete os totais brutos como conciliados.

### 4 · Implemente o Silver

Edite `sql/01_silver.sql`. Faça um JOIN com o cadastro de contas e mantenha os campos descritos no contrato. Use um ANTI JOIN para órfãos. Procure IDs repetidos com GROUP BY e HAVING. Confira se os campos coincidem antes de eliminar cópias. Se os valores divergirem, interrompa o lote ou separe o conflito para revisão.

Para testar só esta etapa, copie `reference/02_gold.sql` para `sql/02_gold.sql` temporariamente. Depois execute:

```bash
python pipeline.py sample build/my_silver --models sql
```

**Aceite.** 100.096 linhas lidas, 100.000 aceitas, 48 duplicatas e 48 órfãs. Nenhuma chave repetida. Documente a regra que impede uma duplicata de somar duas vezes.

### 5 · Construa o Gold e reconcilie

Reescreva `sql/02_gold.sql`. Primeiro agregue entradas e saídas em centavos por banco e mês. Em outra consulta, expanda cada contrato pelos meses ativos. Agregue o saldo e a parcela com deterioração de crédito antes de juntar aos relatórios. Juntar transações diretamente a contratos multiplica valores quando uma conta tem vários contratos.

```bash
python pipeline.py sample build/my_gold --models sql
```

Use o trecho abaixo em um arquivo Python para examinar a tabela final.

```python
import duckdb
db = duckdb.connect('build/my_gold/warehouse.duckdb', read_only=True)
print(db.sql("""
SELECT bank_id, period, reported_in_cents, actual_in_cents, in_gap_cents
FROM gold.bank_month WHERE in_gap_cents <> 0 ORDER BY period
"""))
```

**Aceite.** 240 linhas, 16 divergências de entrada, nenhuma de saída. A soma assinada é zero. A soma absoluta é 200.000 centavos. Em março de 2022, o banco 2 informou US$ 125 a menos. Mostre esse caso na entrevista e explique por que o total agregado esconderia o problema.

### 6 · Teste a escala completa

Extraia `frip_full.zip` dentro de `data/` na raiz. Confirme que existe `data/frip_full/manifest.json`. Se preferir gerar do zero, use `python generate.py data/frip_full --profile full` em um destino vazio. Não é necessário fazer as duas coisas. Reserve alguns GB de disco para saídas e arquivos temporários. Use o perfil pequeno se houver pouca memória.

```bash
python pipeline.py data/frip_full build/full
python baseline.py build/full data/frip_full
python pipeline.py data/frip_full build/my_full --models sql
```

O último comando depende de concluir a etapa 5. Confira 10 milhões de transações válidas e 2.400 linhas banco-mês. Meça tempo, tamanho e memória na sua máquina. Compare com a amostra. Não publique a base completa no repositório.

### 7 · Avalie os alertas

Leia `baseline.py`. A regra usa valor acima do percentil 99,5 por segmento e canal ou quatro eventos da mesma conta na hora encerrada. A referência aprende os limites em 2022–23. Escolha alterações usando 2024. Reserve 2025 para o teste final. Não consulte `evaluation/` antes de gerar as previsões.

**Pergunta de negócio.** No teste completo, 17.408 alertas incluem 7.437 eventos injetados. Quantas revisões seriam necessárias por dia? Compare o custo por evento com o de agrupar os alertas por conta e hora. Explique por que um evento artificialmente marcado não comprova fraude.

### 8 · Modele um Data Warehouse dimensional

Crie `models/dim_bank.sql`, `dim_month.sql` e `fact_bank_month.sql`. Use chaves substitutas e preserve bank_id como chave de negócio. Crie uma dimensão de calendário contínua. Separe transações individuais dos saldos mensais. Para praticar SCD2, simule uma troca de região em uma cópia do cadastro e grave valid_from, valid_to e is_current. Garanta uma única versão válida por data. Teste o mês anterior e o posterior à alteração.

### 9 · Adicione carga incremental

Comece por janeiro e fevereiro e carregue março em uma segunda execução. Registre hash da partição, início, fim, contagem e status em audit_runs. Use uma transação para substituir apenas os meses alterados. Reexecute março duas vezes. A quantidade e o saldo devem permanecer idênticos. Simule um arquivo corrigido em uma pasta separada, com novo manifesto, preservando a origem. Recalcule apenas os períodos afetados e compare o resultado com uma carga completa.

### 10 · Construa o relatório no Power BI

Importe `banks.csv` e `bank_month.csv` de `build/full/`, preservando esses nomes sem a extensão. Relacione banks[bank_id] a bank_month[bank_id] em 1:N, filtro único. Defina period como texto YYYY-MM, month_idx como inteiro e centavos como inteiros de 64 bits. Crie medidas separadas. Ajuste os separadores à configuração regional.

```dax
Absolute Gap USD = SUMX(bank_month, ABS(bank_month[in_gap_cents]) + ABS(bank_month[out_gap_cents])) / 100

Flagged Filings = COUNTROWS(FILTER(bank_month, bank_month[in_gap_cents] <> 0 || bank_month[out_gap_cents] <> 0))

Impaired Share = DIVIDE(SUM(bank_month[impaired_cents]), SUM(bank_month[loans_cents]))

Latest Loans USD = VAR LastMonth = MAX(bank_month[month_idx])
RETURN CALCULATE(SUM(bank_month[loans_cents]), bank_month[month_idx] = LastMonth) / 100
```

Página 1: cartões de divergência absoluta, relatórios sinalizados e saldo do último mês. Página 2: matriz por banco e período com diferença assinada e valores declarados e calculados. Página 3: evolução mensal da participação de crédito deteriorado. Use a razão no contexto de um único mês. Nunca some estoques mensais como se fossem fluxos. Exporte capturas com a indicação “Synthetic data”.

### 11 · Crie um modelo concorrente

Implemente Isolation Forest com atributos como log do valor, canal, segmento e contagem por hora encerrada. Calcule históricos somente com dados disponíveis na data. Ajuste pré-processamento e modelo no treino. Escolha o limiar na validação para o mesmo orçamento de revisões da regra. Compare precisão, recall, PR-AUC e resultados por segmento e cenário. Exclua IDs, rótulos, datas futuras de deterioração e diferenças nos relatórios. Registre parâmetros e limitações em uma ficha de modelo. Explique a razão de cada alerta com atributos observáveis. Não rotule clientes como fraudadores.

### 12 · Organize engenharia e governança

Migre as transformações para dbt em uma branch separada. Defina sources, staging e marts. Adicione unicidade, integridade referencial, valores permitidos, igualdade contábil e testes de reconciliação. Configure a CI para executar suas consultas, pois os testes iniciais usam a referência. Em seguida, orquestre ingestão, validação, transformação e publicação com Airflow. Provoque uma falha de checksum e demonstre que o relatório anterior permanece disponível.

### 13 · Projete uma versão AWS opcional

Comece por um desenho com S3 particionado, Glue Data Catalog, PySpark para Silver, tabelas Iceberg e Redshift para o mart. Mapeie permissões de ingestão, análise e auditoria. Mantenha acesso público bloqueado e segredos fora do Git. Planeje criptografia, orçamento, retenção e remoção de recursos antes de criar serviços pagos. Implemente primeiro um mês e compare os totais com DuckDB. Registre custo, plano de consulta e evidências de execução. Só descreva esses serviços como implementados após validá-los. A versão atual não cria recursos.

### 14 · Documente o que você desenvolveu

Inclua no README em inglês uma tabela com o problema, as decisões e os resultados medidos. Diferencie os arquivos iniciais das suas contribuições. Guarde as capturas, o diagrama e um exemplo rastreável em docs/. Explique por que a solução local em Parquet não oferece sozinha as garantias transacionais de um lakehouse. Não use nomes de clientes, processos reais ou documentos de investigação.

### 15 · Publique no seu GitHub

Crie um repositório vazio chamado `financial-regulatory-intelligence-platform` na sua conta. Revise os arquivos, escolha uma licença se desejar permitir reutilização e execute na raiz do projeto novo:

```bash
git init -b main
git add README.md GUIA_PT.md docs sample sql reference tests .github .gitignore requirements.txt generate.py inspect_data.py pipeline.py baseline.py
git status --short
git diff --cached --stat
git commit -m "Add reproducible synthetic reporting and reconciliation benchmark"
git remote add origin https://github.com/anacamilabernardes/financial-regulatory-intelligence-platform.git
git push -u origin main
```

Antes do commit, adicione explicitamente seus novos arquivos revisados. Confirme que data/, build/, credenciais e ambientes locais ficaram de fora. Depois do push, verifique o resultado da CI e reproduza a instalação em um clone limpo. Use o gerador para distribuir a base grande. O ZIP do projeto já inclui a amostra.

**Descrição sugerida para o GitHub**

> Synthetic financial reporting benchmark with 10M transactions, reproducible SQL reconciliation, data quality checks and time-based anomaly evaluation in Python and DuckDB.
