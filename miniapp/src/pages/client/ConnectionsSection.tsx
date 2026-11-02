import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { Collapse } from "../../components/Collapse";

export function ConnectionsSection({ clashUrl }: { clashUrl: string | null }) {
  return (
    <div className="stack">
      <Collapse title="Подписка">
        <SubscriptionBody url={clashUrl} />
      </Collapse>
    </div>
  );
}

function SubscriptionBody({ url }: { url: string | null }) {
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
