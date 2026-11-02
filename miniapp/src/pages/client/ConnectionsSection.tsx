import { useEffect, useState } from "react";
import QRCode from "qrcode";
import type { AwgConfig } from "../../api/types";
import { AwgConfigList } from "../../components/AwgConfigList";
import { Collapse } from "../../components/Collapse";
import { createAwg, deleteAwg, loadAwg, loadAwgFile } from "./clientApi";

export function ConnectionsSection({ clashUrl }: { clashUrl: string | null }) {
  return (
    <div className="stack">
      <Collapse title="Clash">
        <ClashBody url={clashUrl} />
      </Collapse>
      <Collapse title="AmneziaWG">
        <AwgBody />
      </Collapse>
    </div>
  );
}

function ClashBody({ url }: { url: string | null }) {
  const [qr, setQr] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!url) return;
    QRCode.toDataURL(url, { margin: 1, width: 320 }).then(setQr).catch(() => setQr(""));
  }, [url]);
  if (!url) return <p className="muted">Ссылка скрыта, пока доступ закрыт.</p>;
  return (
    <>
      <p className="muted">Одна ссылка-подписка. В Clash откройте профили и вставьте её как URL. Внутри один узел VLESS через WebSocket.</p>
      <div className="secret">{url}</div>
      <button className="primary" type="button" onClick={() => {
        navigator.clipboard.writeText(url).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        }).catch(() => undefined);
      }}>{copied ? "Скопировано" : "Копировать ссылку"}</button>
      {qr ? <img className="qr" alt="" src={qr} /> : null}
    </>
  );
}

function AwgBody() {
  const [items, setItems] = useState<AwgConfig[]>([]);
  const [used, setUsed] = useState(0);
  const [max, setMax] = useState(0);
  const [error, setError] = useState("");
  const [opened, setOpened] = useState<{ id: number; slot: number; filename: string; config: string } | null>(null);
  const [qr, setQr] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const data = await loadAwg();
    setItems(data.configs);
    setUsed(data.used);
    setMax(data.max_configs);
  }

  useEffect(() => {
    load().catch((exc: Error) => setError(exc.message));
  }, []);

  useEffect(() => {
    if (!opened) {
      setQr("");
      return;
    }
    QRCode.toDataURL(opened.config, { margin: 1, width: 320, errorCorrectionLevel: "L" }).then(setQr).catch(() => setQr(""));
  }, [opened]);

  async function add() {
    setBusy(true);
    setError("");
    try {
      const created = await createAwg();
      setOpened({ id: created.id, slot: created.slot, filename: created.filename, config: created.config });
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function open(item: AwgConfig) {
    if (opened?.id === item.id) {
      setOpened(null);
      return;
    }
    setError("");
    try {
      const file = await loadAwgFile(item.id);
      setOpened({ id: item.id, slot: file.slot, filename: file.filename, config: file.config });
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Config failed");
    }
  }

  async function remove(item: AwgConfig) {
    if (!window.confirm(`Удалить конфиг #${item.slot}?`)) return;
    setError("");
    try {
      await deleteAwg(item.id);
      if (opened?.id === item.id) setOpened(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Delete failed");
    }
  }

  function download() {
    if (!opened) return;
    const blob = new Blob([opened.config], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = opened.filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <div className="row">
        <span className="muted">{used}/{max}</span>
        <button className="primary" type="button" disabled={busy || used >= max} onClick={add}>Добавить конфиг</button>
      </div>
      <p className="muted">Конфиги WireGuard для Amnezia. Статус берётся из рукопожатия панели.</p>
      {error ? <p className="bad">{error}</p> : null}
      <AwgConfigList
        items={items}
        onOpen={open}
        onDelete={remove}
        renderDetail={(item) => opened?.id === item.id ? (
          <Collapse title={`Файл #${opened.slot}`} defaultOpen>
            <pre className="code-block">{opened.config}</pre>
            <button className="primary" type="button" onClick={download}>Скачать {opened.filename}</button>
            {qr ? <img className="qr" alt="" src={qr} /> : <p className="muted">QR не помещается, скачайте файл.</p>}
          </Collapse>
        ) : null}
      />
    </>
  );
}
