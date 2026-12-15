// AI contribution: 50% or more AI-generated
import { Button, Group, Stack, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "../../../shared/api/generated";
import { EmptyState, ErrorState, LoadingState } from "../../../shared/ui";

type FailedEmail = components["schemas"]["FailedEmail"];
type Page = components["schemas"]["PaginatedFailedEmailList"];

async function getFailedEmails(page: number): Promise<Page> {
  const response = await fetch(`/api/staff/failed-emails/?page=${page}`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error("Failed to load emails");
  const data: unknown = await response.json();
  if (
    typeof data !== "object" ||
    data === null ||
    !("results" in data) ||
    !Array.isArray(data.results)
  ) {
    throw new Error("Invalid email list response");
  }
  return data as Page;
}

export function FailedEmails() {
  const { t, i18n } = useTranslation();
  const [page, setPage] = useState(1);
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["failed-emails", page],
    queryFn: () => getFailedEmails(page),
    gcTime: 0,
  });
  const locale = i18n.resolvedLanguage === "en" ? "en-CA" : "fr-CA";
  return (
    <Stack>
      <Title order={1}>{t("app.staffNav.failedEmails")}</Title>
      <Text c="dimmed">{t("staff.failedEmails.description")}</Text>
      {isPending ? (
        <LoadingState />
      ) : isError ? (
        <ErrorState onRetry={() => void refetch()} />
      ) : !data || data.results.length === 0 ? (
        <EmptyState title={t("staff.failedEmails.empty")} />
      ) : (
        <>
          <FailedEmailTable emails={data.results} locale={locale} />
          <Group>
            <Button disabled={!data.previous} onClick={() => setPage(page - 1)}>
              {t("staff.failedEmails.previous")}
            </Button>
            <Text>{t("staff.failedEmails.page", { page })}</Text>
            <Button disabled={!data.next} onClick={() => setPage(page + 1)}>
              {t("staff.failedEmails.next")}
            </Button>
          </Group>
        </>
      )}
    </Stack>
  );
}

function FailedEmailTable({ emails, locale }: { emails: FailedEmail[]; locale: string }) {
  const { t } = useTranslation();
  const formatter = new Intl.DateTimeFormat(locale, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "America/Montreal",
  });
  return (
    <Table.ScrollContainer minWidth={500}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t("staff.failedEmails.recipient")}</Table.Th>
            <Table.Th>{t("staff.failedEmails.template")}</Table.Th>
            <Table.Th>{t("staff.failedEmails.date")}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {emails.map((email) => (
            <Table.Tr key={email.id}>
              <Table.Td>{email.to_email || t("staff.failedEmails.recipientUnavailable")}</Table.Td>
              <Table.Td>
                {t(
                  `staff.emailTemplates.${email.template_key.replace(/_([a-z])/g, (_, letter: string) => letter.toUpperCase())}`,
                  { defaultValue: email.template_key },
                )}
              </Table.Td>
              <Table.Td>{formatter.format(new Date(email.created_at))}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}
