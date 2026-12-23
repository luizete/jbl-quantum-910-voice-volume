#!/usr/bin/env python3
"""Ajusta o volume dos avisos de voz do JBL Quantum 910 pelo dongle USB (Windows).

Uso:  python q910_voz.py status|baixo|mudo|restaurar [--simular]

Altera uma unica configuracao do fone: a NVKEY 0xF23E (volume dos avisos de voz).
Nao mexe no firmware. Ferramenta nao oficial, use por sua conta e risco.
"""
import argparse
import ctypes as C
import ctypes.wintypes as W
import json
import queue
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

CHAVE = 0xF23E
FONE = 0x80                 # 0x80 = fone, 0x00 = dongle
LER_NV, GRAVAR_NV = 0x0A0C, 0x0A01
RESPOSTA = 0x5B

# 4 bytes de cabecalho + 16 niveis de volume (0 a 100%)
ORIGINAL = bytes.fromhex("100f0f0000272c31363b4144484c5054575a5d64")
VALORES = {
    "restaurar": ORIGINAL,
    "baixo": ORIGINAL[:5] + b"\x27" * 15,   # 39%: menor nivel audivel da tabela original
    "mudo": ORIGINAL[:4] + b"\x00" * 16,    # 0%: tambem silencia o aviso de bateria fraca
}
NOMES = {ORIGINAL: "original (100%)", VALORES["baixo"]: "baixo (39%)", VALORES["mudo"]: "mudo (0%)"}
BACKUP = Path(__file__).resolve().parent / "backup_F23E.json"

k32 = C.WinDLL("kernel32", use_last_error=True)
hid = C.WinDLL("hid", use_last_error=True)
k32.CreateFileW.restype = W.HANDLE
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.DWORD, W.HANDLE]
k32.WriteFile.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
k32.CloseHandle.argtypes = [W.HANDLE]
hid.HidD_GetInputReport.argtypes = [W.HANDLE, C.c_void_p, W.ULONG]


def caminho_do_dongle():
    ps = ("(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like "
          "'HID\\VID_0ECB&PID_2088&MI_05&COL01*' } | Select-Object -First 1).InstanceId")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    inst = r.stdout.strip()
    if not inst:
        raise SystemExit("Dongle do Quantum 910 (0ECB:2088) nao encontrado.")
    return "\\\\?\\" + inst.lower().replace("\\", "#") + "#{4d1e55b2-f16f-11cf-88cb-001111000030}"


class Fone:
    """Protocolo RACE (Airoha) sobre HID: envia no report 0x06, busca respostas no 0x07."""

    def __enter__(self):
        self.h = k32.CreateFileW(caminho_do_dongle(), 0xC0000000, 3, None, 3, 0, None)
        if self.h in (None, C.c_void_p(-1).value):
            raise SystemExit(f"Nao consegui abrir o dongle (erro {C.get_last_error()}).")
        self.fila, self.ativo, self.buf = queue.Queue(), True, {0x00: b"", 0x80: b""}
        self.leitor = threading.Thread(target=self._receber, daemon=True)
        self.leitor.start()
        time.sleep(0.2)     # descarta respostas antigas presas no dongle
        return self

    def __exit__(self, *_):
        self.ativo = False
        self.leitor.join(1)
        k32.CloseHandle(self.h)

    def _receber(self):
        while self.ativo:
            b = C.create_string_buffer(64)
            b[0] = 7
            if hid.HidD_GetInputReport(self.h, b, 64) and b.raw[1]:
                d = b.raw
                alvo = d[2] & 0x80
                self.buf[alvo] += d[3:3 + d[1]]
                self._separar(alvo)
            else:
                time.sleep(0.004)

    def _separar(self, alvo):
        while True:
            x = self.buf[alvo]
            i = x.find(b"\x05")
            x = x[i:] if i >= 0 else b""
            self.buf[alvo] = x
            if len(x) < 6:
                return
            if x[1] not in (0x5A, 0x5B, 0x5C, 0x5D):
                self.buf[alvo] = x[1:]
                continue
            tam, cmd = struct.unpack_from("<HH", x, 2)
            if len(x) < 4 + tam:
                return
            self.fila.put((alvo, x[1], cmd, x[6:4 + tam]))
            self.buf[alvo] = x[4 + tam:]

    def pedir(self, cmd, dados, valida=lambda d: True, espera=1.5):
        while not self.fila.empty():
            self.fila.get()
        race = b"\x05\x5a" + struct.pack("<HH", 2 + len(dados), cmd) + dados
        pacote = (bytes([6, len(race), FONE]) + race).ljust(62, b"\0")
        n = W.DWORD()
        if not k32.WriteFile(self.h, pacote, 62, C.byref(n), None):
            raise SystemExit(f"Falha ao enviar para o dongle (erro {C.get_last_error()}).")
        fim = time.time() + espera
        while time.time() < fim:
            try:
                alvo, tipo, c, d = self.fila.get(timeout=0.1)
            except queue.Empty:
                continue
            if (alvo, tipo, c) == (FONE, RESPOSTA, cmd) and valida(d):
                return d
        return None

    def ler(self):
        ch = struct.pack("<H", CHAVE)
        d = self.pedir(LER_NV, ch + struct.pack("<H", 1000), lambda d: d[1:3] == ch)
        if d is None:
            raise SystemExit("O fone nao respondeu. Ele esta ligado e conectado ao dongle?")
        if d[0] != 0:
            raise SystemExit("Este fone nao tem a configuracao F23E. Nada foi alterado.")
        return d[5:5 + struct.unpack_from("<H", d, 3)[0]]

    def gravar(self, valor):
        d = self.pedir(GRAVAR_NV, struct.pack("<H", CHAVE) + valor)
        if d is None or d[0] != 0:
            raise SystemExit(f"Gravacao nao confirmada (resposta: {d.hex() if d else 'nenhuma'}). Rode 'status'.")
        time.sleep(0.3)
        if self.ler() != valor:
            raise SystemExit("O valor relido nao confere. Rode 'restaurar'.")


def main():
    ap = argparse.ArgumentParser(description="Volume dos avisos de voz do JBL Quantum 910")
    ap.add_argument("acao", choices=["status", "baixo", "mudo", "restaurar"])
    ap.add_argument("--simular", action="store_true", help="mostra o que faria, sem gravar")
    a = ap.parse_args()
    with Fone() as fone:
        atual = fone.ler()
        print("Atual:", NOMES.get(atual, "desconhecido"), atual.hex())
        if a.acao == "status":
            return
        novo = VALORES[a.acao]
        if atual not in NOMES:
            raise SystemExit("Valor diferente do esperado (outro firmware?). Por seguranca, nada foi gravado.")
        if atual == novo:
            print("Ja esta assim, nada a fazer.")
            return
        if a.simular:
            print("Simulacao, gravaria:", NOMES[novo], novo.hex())
            return
        if not BACKUP.exists():
            BACKUP.write_text(json.dumps({"chave": "F23E", "valor": atual.hex()}))
        fone.gravar(novo)
        print("Pronto:", NOMES[novo])


if __name__ == "__main__":
    sys.exit(main())
