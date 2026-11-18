import { useEffect, useState } from "react";
import { Button, Card, CardContent, Stack, Typography } from "@mui/material";
import QRCode from "qrcode";

export function ConnectionsSection({ clashUrl }: { clashUrl: string | null }) {
  if (!clashUrl) {
    return (
      <Typography color="text.secondary">
        Ссылки скрыты, пока доступ закрыт.
      </Typography>
    );
  }
  return (
    <Card>
      <CardContent>
        <Typography variant="h2">Подписка</Typography>
        <Typography color="text.secondary" sx={{ mt: 1 }}>
          В Clash или Hiddify откройте профили и добавьте ссылку как URL. Клиент
          получит один узел VLESS через WebSocket и будет обновлять остаток
          трафика сам.
        </Typography>
        <Secret value={clashUrl} label="Копировать подписку" />
      </CardContent>
    </Card>
  );
}

function Secret({ value, label }: { value: string | null; label: string }) {
  const [qr, setQr] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!value) return;
    QRCode.toDataURL(value, { margin: 1, width: 280 })
      .then(setQr)
      .catch(() => setQr(""));
  }, [value]);
  if (!value) return null;
  return (
    <Stack spacing={1.5} sx={{ mt: 2 }}>
      <Typography
        sx={{
          wordBreak: "break-all",
          fontFamily: "ui-monospace, monospace",
          fontSize: 13,
        }}
      >
        {value}
      </Typography>
      <Button
        variant="contained"
        onClick={() => {
          navigator.clipboard
            .writeText(value)
            .then(() => {
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1500);
            })
            .catch(() => undefined);
        }}
      >
        {copied ? "Скопировано" : label}
      </Button>
      {qr ? (
        <img alt="" src={qr} style={{ width: 220, borderRadius: 12 }} />
      ) : null}
    </Stack>
  );
}
