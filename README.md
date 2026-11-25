# Calculadora Fiscal

Aplicativo para Windows que reúne dois motores da Reforma Tributária do Consumo e um gerador de DANFSe. Foi pensado para o contador informar os dados de uma operação, conferir o retorno por item e guardar a memória de cálculo.

| Aba | Use para |
| --- | --- |
| **Regime Regular** | Calcular CBS (Contribuição sobre Bens e Serviços), IBS (Imposto sobre Bens e Serviços) estadual e municipal e Imposto Seletivo quando retornado pelo motor. Aceita vários itens por operação. |
| **Simples Nacional** | Calcular IBS e CBS sobre uma operação a partir do tipo de documento, do CRT, da atividade e da classificação tributária. |
| **Gerar DANFSe** | Converter o XML de uma NFS-e do padrão nacional em seu documento auxiliar em PDF. |

## Abrir no Windows

1. Extraia todo o ZIP da versão para uma pasta local.
2. Dentro da pasta **CalculadoraFiscal**, abra `CalculadoraFiscal.exe`.
3. Mantenha a pasta `_internal` ao lado do executável. Ela contém o Java, os motores fiscais, a base de dados e o gerador de PDF. O pacote completo já inclui o Java usado pelo aplicativo.

Para conferir a instalação, abra **Ajuda → Diagnóstico dos motores**. O diagnóstico mostra a disponibilidade dos dois motores, a versão da base fiscal quando informada e a presença do gerador de DANFSe.

Use as três abas para alternar entre os módulos. O menu **Ferramentas** oferece a consulta de classificação e a exportação conforme a aba e o resultado disponíveis. Em **Ajuda → Como usar esta aba**, você encontra as instruções do módulo aberto.

O repositório contém o código-fonte. Quem recebeu os arquivos por **Code → Download ZIP** pode seguir as instruções em [Compilar o executável](#compilar-o-executável).

## Regime Regular

1. Informe a data do fato gerador no formato `AAAA-MM-DD`, selecione a **UF** e preencha **Município (IBGE)** com 7 dígitos.
2. Preencha **NCM ou NBS** com 8 ou 9 dígitos, respectivamente. Informe o **cClassTrib** (código de classificação tributária) com 6 dígitos e a **Base de cálculo**. Quando a operação exigir quantidade e unidade, preencha os dois campos.
3. Nas operações datadas a partir de 2027, informe **CBS (%)**, **IBS estadual (%)** e **IBS municipal (%)** para simular. Para datas anteriores, o motor consulta a base fiscal empacotada.
4. Clique em **Adicionar item** para cada linha da operação. Depois clique em **Calcular operação**.
5. No painel **Resultado**, confira a base de IBS/CBS, os valores retornados e a situação de cada item. **Simulado** indica que o motor usou as alíquotas informadas.

### Exemplo de simulação

Clique em **Carregar exemplo** para preencher um caso de teste e adicionar o item. A tabela abaixo mostra os dados usados.

| Campo | Valor de teste |
| --- | --- |
| Data | `2027-03-10` |
| UF e município IBGE | `RS` e `4314902` |
| NCM e cClassTrib | `10063021` e `200003` |
| Base de cálculo | `100,00` |
| Quantidade e unidade | `20` e `KG` |
| CBS, IBS estadual e IBS municipal | `8,8`, `0,05` e `0,05`, respectivamente |

Se preencheu a tabela manualmente, clique em **Adicionar item**. Depois clique em **Calcular operação**. O resultado esperado é **Simulação com alíquotas informadas** e o item aparece como **Simulado**. Os percentuais são dados de teste. Para uma operação real, use os dados e o enquadramento aplicáveis ao caso.

## Simples Nacional

1. Informe a data da operação, selecione o **Tipo de documento** e indique o **CRT** (Código de Regime Tributário).
2. Informe o **Código da atividade** com 2 dígitos e o **cClassTrib** com 6 dígitos. Preserve os zeros à esquerda. Use **Ferramentas → Consultar classificação por data** para consultar as atividades da base local.
3. Preencha a **Base de cálculo**. Informe os percentuais de **IBS do Simples** e **CBS do Simples** conforme o cenário. O campo **Imposto Seletivo** recebe um valor em reais, quando aplicável.
4. Clique em **Resultado**, ao lado de **Imposto Seletivo**. Confira IBS, CBS e a situação do item no painel à direita.

### Exemplo de conferência

Clique em **Carregar exemplo** ou informe a data `2027-03-15`, o documento `55`, o CRT `1`, a atividade `01` e o cClassTrib `000001`. A base é `950,00`, o IBS é `1,25`, a CBS é `2,75` e o Imposto Seletivo é `50,00`.

Para esses dados de teste, o item aparece como **Calculado**, com **IBS de R$ 11,88** e **CBS de R$ 26,12**.

## Gerar DANFSe

1. Abra a aba **Gerar DANFSe**.
2. Clique em **Escolher XML** e selecione o arquivo `.xml` de uma NFS-e já emitida no padrão nacional. O arquivo pode ter até **5 MiB**.
3. Clique em **Gerar PDF DANFSe**, escolha o nome e a pasta e salve.
4. Abra o PDF e confira os dados da nota com o XML de origem. Use **Limpar seleção** antes de compartilhar a tela ou trocar de documento.

## Conferir e guardar um cálculo

- Use **Ferramentas → Consultar classificação por data** na aba do regime correspondente. No Simples Nacional, a consulta usa também o tipo de documento selecionado.
- Confira a versão da base no fim do painel **Resultado**. Se algum item aparecer como **Sem cálculo** ou **Dados a conferir**, leia a mensagem desse item antes de usar os totais.
- Na aba em que fez o cálculo, clique em **Exportar JSON** no painel de resultado ou em **Ferramentas → Exportar memória de cálculo**. O arquivo contém os dados informados, o retorno do motor, a situação do cálculo e as versões disponíveis.
- Se você alterar os dados usados no cálculo, calcule novamente para atualizar o resultado e liberar a exportação.

## Solução de problemas

| Mensagem ou sintoma | O que fazer |
| --- | --- |
| **Instalação incompleta. Falta java.exe.** | Se estiver usando o `.exe`, extraia o pacote completo e confira `_internal\runtime\java\bin\java.exe`. Se estiver rodando `app.py`, copie a pasta `_internal\runtime` completa do pacote para junto de `app.py` e confira `runtime\java\bin\java.exe`. A aplicação usa o Java dessa pasta, junto dos motores e da base fiscal. |
| **Gerador DANFSe ausente** | Confira se a pasta `_internal\runtime` da distribuição contém `danfse.exe`. Se faltar, extraia novamente o pacote completo. |
| **O gerador recusou o XML** | Confira se o arquivo é o XML da nota emitida no padrão nacional e se está preenchido e dentro do limite de tamanho. |
| **Itens obrigatórios** no Regime Regular | Clique em **Adicionar item** antes de **Calcular operação**. Se mudou a data e o app pedir para refazer os itens, use **Limpar itens** e adicione-os de novo com as alíquotas adequadas ao cenário. |

## Processamento local

O aplicativo usa a base fiscal que acompanha o pacote. Os motores Java são iniciados sob demanda e escutam em `127.0.0.1`, em portas escolhidas pelo Windows, com uma chave de sessão. O gerador desktop processa o XML e devolve o PDF pelo próprio processo, sem abrir porta de rede. Os componentes são encerrados com o aplicativo. A gravação da memória de cálculo e do PDF ocorre no local escolhido pelo usuário.

Guarde documentos de clientes e arquivos exportados em pastas de trabalho separadas do repositório. Use casos demonstrativos ao compartilhar capturas ou reproduzir erros.

## Compilar o executável

Para compilar no Windows de 64 bits, use **Python 3.11+ de 64 bits com Tkinter**, **PyInstaller 6.22.3**, **JDK 21** e uma instalação de **Go compatível com o módulo** [go.mod](calculadora-rtc-gerador-danfse/go.mod).

Na pasta do projeto, instale as dependências Python e o PyInstaller. Execute o script com os caminhos da sua máquina.

```powershell
& 'C:\caminho\python.exe' -m pip install -r requirements.txt 'PyInstaller==6.22.3'
.\build_exe.ps1 -Python 'C:\caminho\python.exe' -Jdk 'C:\caminho\jdk-21' -Go 'C:\caminho\go\bin\go.exe'
```

O script prepara a base fiscal SQLite com as migrações Flyway, compila os motores Java e o gerador Go e roda [check_runtime.py](check_runtime.py) antes de empacotar. O resultado fica em `dist\CalculadoraFiscal-<data-hora-id>\CalculadoraFiscal`. Teste a pasta completa em um Windows limpo com um usuário comum antes de preparar a distribuição assinada.

Para trabalhar na interface em Python, instale as dependências com `py -3 -m pip install -r requirements.txt`, copie a pasta `_internal\runtime` de um build para junto de `app.py`, com o nome `runtime`, e rode `py -3 .\app.py`. O script `start.ps1` também usa o ambiente local `.venv` quando ele estiver disponível.

## Componentes da Receita Federal

O projeto integra os componentes abaixo e mantém os arquivos de licença MIT de cada um.

- Regime Regular. [Código de origem](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular) · [Licença](calculadora-rtc-regime-regular/LICENSE)
- Simples Nacional. [Código de origem](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional) · [Licença](calculadora-rtc-simples-nacional/LICENSE)
- Gerador de DANFSe. [Código de origem](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse) · [Licença](calculadora-rtc-gerador-danfse/LICENSE)
