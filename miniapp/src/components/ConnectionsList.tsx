import { Box, IconButton, Stack, Typography } from "@mui/material";
import type { SessionEvent } from "../api/types";
import { formatDate } from "../format";

export function ConnectionsList({
  items,
  total,
  offset,
  limit,
  emptyText,
  onPrev,
  onNext,
}: {
  items: SessionEvent[];
  total: number;
  offset: number;
  limit: number;
  emptyText: string;
  onPrev: () => void;
  onNext: () => void;
}) {
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + items.length, total);
  const canPrev = offset > 0;
  const canNext = offset + limit < total;

  if (!items.length && total === 0) {
    return (
      <Typography color="text.secondary" sx={{ mt: 1 }}>
        {emptyText}
      </Typography>
    );
  }

  return (
    <Stack spacing={1} sx={{ mt: 1 }}>
      <Box
        sx={{
          maxHeight: 320,
          overflowY: "auto",
          pr: 0.5,
        }}
      >
        <Stack spacing={1}>
          {items.map((item) => (
            <Stack
              key={item.id}
              direction="row"
              sx={{ justifyContent: "space-between", gap: 1 }}
            >
              <div>
                <Typography>{item.protocol}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {item.source_ip}
                </Typography>
              </div>
              <Typography
                variant="body2"
                color="text.secondary"
                sx={{ textAlign: "right", whiteSpace: "nowrap" }}
              >
                {formatDate(item.started_at)}
                {item.ended_at
                  ? ` – ${formatDate(item.ended_at)}`
                  : " · сейчас"}
              </Typography>
            </Stack>
          ))}
        </Stack>
      </Box>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Typography variant="body2" color="text.secondary">
          {from}–{to} из {total}
        </Typography>
        <Stack direction="row" spacing={0.5}>
          <IconButton
            aria-label="Назад"
            size="small"
            disabled={!canPrev}
            onClick={onPrev}
          >
            <Typography component="span" sx={{ fontSize: 18, lineHeight: 1 }}>
              ←
            </Typography>
          </IconButton>
          <IconButton
            aria-label="Дальше"
            size="small"
            disabled={!canNext}
            onClick={onNext}
          >
            <Typography component="span" sx={{ fontSize: 18, lineHeight: 1 }}>
              →
            </Typography>
          </IconButton>
        </Stack>
      </Stack>
    </Stack>
  );
}
