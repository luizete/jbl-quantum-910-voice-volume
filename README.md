# JBL Quantum 910: volume dos avisos de voz

O JBL Quantum 910 fala avisos como o de bateria fraca em volume máximo, e o QuantumENGINE não tem opção para mudar isso. Esta ferramenta baixa o volume desses avisos **sem trocar o firmware**.

*English: unofficial Windows tool that lowers the JBL Quantum 910 voice prompt volume by editing one headset setting (NVKEY `0xF23E`) through the USB dongle. No firmware modification.*

> **Não oficial.** Sem vínculo com a JBL, a Harman ou a Airoha. Ela grava uma configuração no fone; use por sua conta e risco.

## Uso

Precisa de Windows, Python 3 e do fone ligado e conectado pelo dongle USB. Não há dependências para instalar.

```powershell
python q910_voz.py status       # mostra o valor atual
python q910_voz.py baixo        # avisos em 39%
python q910_voz.py restaurar    # volta ao original (100%)
```

Acrescente `--simular` para ver o que seria gravado, sem gravar.

Existe também `mudo` (0%), que **ainda não foi testado**.

## O que foi testado

| | |
|---|---|
| Fone | JBL Quantum 910 Wireless (USB `0ECB:2088`), uma unidade |
| Firmware | 3.3.0 |
| `baixo` | Funciona, com efeito imediato, sem religar o fone |
| Ainda não verificado | `mudo`, conexão por Bluetooth, outros firmwares e as versões 910P e 910X |

Se o valor atual não for um dos conhecidos, a ferramenta não grava nada.

## Como funciona

O fone usa um chip Airoha AB1568 e guarda ajustes em chaves chamadas NVKEY. A `0xF23E` é o volume dos avisos de voz:

```
10 0f 0f 00 | 00 27 2c 31 36 3b 41 44 48 4c 50 54 57 5a 5d 64
cabeçalho   | 16 níveis, de 0% a 100%
```

O fone vem no nível 15, ou seja, 100%. A opção `baixo` troca todos os níveis audíveis por `0x27` (39%), o menor da tabela original.

### Protocolo

- Coleção HID com usage page `0xFF13`.
- Envio pelo output report `0x06`, com 62 bytes: `06 <tamanho> <alvo> 05 5A <tamanho LE16> <comando LE16> <dados>`.
- Alvo `0x80` é o fone e `0x00` é o dongle.
- As respostas precisam ser buscadas com `HidD_GetInputReport` no report `0x07`. Com `ReadFile`, nada chegou nos testes.
- Ler NVKEY: comando `0x0A0C`, dados `<chave LE16> <tamanho máximo LE16>`.
- Gravar NVKEY: comando `0x0A01`, dados `<chave LE16> <valor>`.

### O que não funcionou no 910

- Feature reports `0x6D`/`0x6E` ("voice prompt state"): o dongle não os declara.
- `0x2C83` módulo 9, o comando de avisos de voz da biblioteca Airoha: sem resposta.
- `0x0901` módulo 1, usado no AKG N9: sem resposta.
- `0x2C83` módulo 6: é o retorno do microfone (sidetone), não os avisos de voz.

## Créditos

- [Q910VPC](https://github.com/DeBoogie/Q910VPC), de DeBoogie (fora do ar), que mostrou que era possível
- [AB1562E-depumping](https://github.com/YangZhengCQ/AB1562E-depumping), [JBL-Headphones-Linux](https://github.com/Wayn-Git/JBL-Headphones-Linux) e [akg-n9-control](https://github.com/Yared98/akg-n9-control), pela documentação do protocolo RACE

Feito com ajuda do Claude Code.
