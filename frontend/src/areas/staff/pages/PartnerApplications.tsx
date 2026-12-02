// AI contribution: 50% or more AI-generated
import {
  Button,
  Drawer,
  Group,
  Modal,
  Select,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { logger } from "../../../shared/logger";
import { EmptyState, ErrorState, LoadingState, Notice } from "../../../shared/ui";
import {
  DecisionFailed,
  decide,
  listApplications,
  type Application,
  type Decision,
} from "../../../features/stores/partnerApplicationsApi";

function useReviewState() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Application | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState(false);
  const [outcome, setOutcome] = useState<"success" | "error" | null>(null);
  return {
    status,
    setStatus,
    page,
    setPage,
    selected,
    setSelected,
    decision,
    setDecision,
    reason,
    setReason,
    reasonError,
    setReasonError,
    outcome,
    setOutcome,
  };
}

function useDecisionMutation(state: ReturnType<typeof useReviewState>, language: string) {
  const { reason, setDecision, setSelected, setPage, setReason, setOutcome } = state;
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ application, action }: { application: Application; action: Decision }) =>
      decide(application, action, reason, language),
    onSuccess: () => {
      setDecision(null);
      setSelected(null);
      setPage(1);
      setReason("");
      setOutcome("success");
      void queryClient.invalidateQueries({ queryKey: ["partner-applications"] });
    },
    onError: (error) => {
      if (!(error instanceof DecisionFailed) || error.status >= 500) {
        logger.error("partner_application_request_failed");
      }
      setDecision(null);
      setSelected(null);
      setPage(1);
      setOutcome("error");
      void queryClient.invalidateQueries({ queryKey: ["partner-applications"] });
    },
  });
}

function usePartnerApplications() {
  const { t, i18n } = useTranslation();
  const state = useReviewState();
  const { status, page, setDecision, setReasonError } = state;
  const query = useQuery({
    queryKey: ["partner-applications", status, page],
    queryFn: () => listApplications(status, page),
    gcTime: 0,
  });
  const mutation = useDecisionMutation(state, i18n.resolvedLanguage === "en" ? "en" : "fr");
  const translationKey = "store.partnerReview";
  const failure = mutation.error instanceof DecisionFailed ? mutation.error : null;
  const errorMessage =
    failure?.message ||
    t(`${translationKey}.${failure?.status === 409 ? "alreadyDecidedMessage" : "errorMessage"}`);
  const camel = (value: string) =>
    value.replace(/_([a-z])/g, (_, letter: string) => letter.toUpperCase());
  const date = (value: string) =>
    new Intl.DateTimeFormat(i18n.resolvedLanguage === "en" ? "en-CA" : "fr-CA", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: "America/Montreal",
    }).format(new Date(value));
  const closeDecision = () => {
    if (!mutation.isPending) {
      setDecision(null);
      setReasonError(false);
    }
  };
  return { ...state, t, translationKey, query, mutation, errorMessage, camel, date, closeDecision };
}

type ReviewState = ReturnType<typeof usePartnerApplications>;

function ReviewPage(state: ReviewState) {
  const { t, translationKey, status, setStatus, setPage, outcome, errorMessage } = state;
  return (
    <Stack gap="md">
      <Title order={1}>{t(`${translationKey}.title`)}</Title>
      <Select
        label={t(`${translationKey}.filter`)}
        value={status}
        allowDeselect={false}
        onChange={(value) => {
          setStatus(value ?? "");
          setPage(1);
        }}
        data={[
          { value: "", label: t(`${translationKey}.all`) },
          ...(["submitted", "approved", "rejected"] as const).map((value) => ({
            value,
            label: t(`${translationKey}.${value}`),
          })),
        ]}
      />
      {outcome && (
        <Notice type={outcome} title={t(`${translationKey}.${outcome}`)}>
          {outcome === "error" ? errorMessage : t(`${translationKey}.successMessage`)}
        </Notice>
      )}
      <ApplicationList {...state} />
      <ApplicationDrawer {...state} />
      <DecisionModal {...state} />
    </Stack>
  );
}

function DetailRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <Text fw={600}>{label}</Text>
      <Text style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{value || "—"}</Text>
    </div>
  );
}

function applicationAddress(application: Application) {
  return [
    application.street_number,
    application.street_name,
    application.unit,
    application.city,
    application.postal_code,
  ]
    .filter(Boolean)
    .join(", ");
}

function ApplicationDetails(state: ReviewState) {
  const { selected, t, translationKey, date, camel } = state;
  if (!selected) return null;
  return (
    <>
      {(
        [
          ["status", t(`${translationKey}.${selected.status}`)],
          ["received", date(selected.created_at)],
          [
            "businessType",
            t(`store.partnerApplication.businessTypes.${camel(selected.business_type)}`),
          ],
          ["neq", selected.neq],
          ["website", selected.website],
          ["address", applicationAddress(selected)],
          ["contact", `${selected.contact_first_name} ${selected.contact_last_name}`],
          ["contactRole", selected.contact_role],
          ["email", selected.contact_email],
          ["phone", selected.contact_phone],
          [
            "categories",
            selected.goods_categories
              .map((code) => t(`listing.categories.${camel(code)}`, { defaultValue: code }))
              .join(", "),
          ],
          [
            "frequency",
            t(`store.partnerApplication.donationFrequency.${selected.expected_frequency}`),
          ],
          ["hours", selected.opening_hours],
          ["message", selected.message],
          [
            "language",
            t(`${translationKey}.${selected.language === "en" ? "languageEn" : "languageFr"}`),
          ],
          ["reason", selected.decision_reason],
          ["decided", selected.decided_at ? date(selected.decided_at) : null],
        ] as [string, string | null][]
      ).map(([label, value]) => (
        <DetailRow key={label} label={t(`${translationKey}.${label}`)} value={value} />
      ))}
    </>
  );
}
function ApplicationRows({
  applications,
  t,
  translationKey,
  date,
  onSelect,
}: {
  applications: Application[];
  t: ReviewState["t"];
  translationKey: string;
  date: (value: string) => string;
  onSelect: (application: Application) => void;
}) {
  return (
    <>
      {applications.map((item) => (
        <Table.Tr key={item.id}>
          <Table.Td>{item.business_name}</Table.Td>
          <Table.Td>{item.contact_email}</Table.Td>
          <Table.Td>{t(`${translationKey}.${item.status}`)}</Table.Td>
          <Table.Td>{date(item.created_at)}</Table.Td>
          <Table.Td>
            <Button
              variant="subtle"
              aria-label={t(`${translationKey}.viewName`, { name: item.business_name })}
              onClick={() => onSelect(item)}
            >
              {t(`${translationKey}.view`)}
            </Button>
          </Table.Td>
        </Table.Tr>
      ))}
    </>
  );
}
function ApplicationsTable(state: ReviewState) {
  const { t, translationKey, query, date, setSelected, setOutcome } = state;
  if (!query.data) return null;
  return (
    <Table.ScrollContainer minWidth={650}>
      <Table striped highlightOnHover withTableBorder>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t(`${translationKey}.business`)}</Table.Th>
            <Table.Th>{t(`${translationKey}.contact`)}</Table.Th>
            <Table.Th>{t(`${translationKey}.status`)}</Table.Th>
            <Table.Th>{t(`${translationKey}.received`)}</Table.Th>
            <Table.Th>{t(`${translationKey}.actions`)}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          <ApplicationRows
            applications={query.data.results}
            t={t}
            translationKey={translationKey}
            date={date}
            onSelect={(application) => {
              setSelected(application);
              setOutcome(null);
            }}
          />
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}
function ApplicationList(state: ReviewState) {
  const { query, t, translationKey, page, setPage } = state;
  return (
    <>
      {query.isPending ? (
        <LoadingState />
      ) : query.isError ? (
        <ErrorState onRetry={() => void query.refetch()} />
      ) : !query.data.results.length ? (
        <EmptyState title={t(`${translationKey}.empty`)} />
      ) : (
        <>
          <ApplicationsTable {...state} />
          <Group>
            <Button
              variant="default"
              disabled={!query.data.previous}
              onClick={() => setPage((p) => p - 1)}
            >
              {t(`${translationKey}.previous`)}
            </Button>
            <Text>{t(`${translationKey}.page`, { page })}</Text>
            <Button
              variant="default"
              disabled={!query.data.next}
              onClick={() => setPage((p) => p + 1)}
            >
              {t(`${translationKey}.next`)}
            </Button>
          </Group>
        </>
      )}
    </>
  );
}
function ApplicationDrawer(state: ReviewState) {
  const { selected, setSelected, setReason, setReasonError, setDecision, t, translationKey } =
    state;
  return (
    <Drawer
      opened={!!selected}
      onClose={() => setSelected(null)}
      title={selected?.business_name}
      position="right"
      size="lg"
    >
      {selected && (
        <Stack>
          <ApplicationDetails {...state} />
          {selected.can_decide && (
            <Group>
              <Button
                onClick={() => {
                  setReason("");
                  setReasonError(false);
                  setDecision("approve");
                }}
              >
                {t(`${translationKey}.approve`)}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  setReason("");
                  setReasonError(false);
                  setDecision("reject");
                }}
              >
                {t(`${translationKey}.reject`)}
              </Button>
            </Group>
          )}
        </Stack>
      )}
    </Drawer>
  );
}
function DecisionModal(state: ReviewState) {
  const { decision, selected, closeDecision, mutation, t, translationKey } = state;
  return (
    <Modal
      opened={!!decision && !!selected}
      onClose={closeDecision}
      title={decision ? t(`${translationKey}.${decision}Title`) : ""}
      closeOnClickOutside={!mutation.isPending}
      closeOnEscape={!mutation.isPending}
    >
      <DecisionContent {...state} />
    </Modal>
  );
}
function DecisionContent(state: ReviewState) {
  const {
    decision,
    selected,
    reason,
    setReason,
    reasonError,
    setReasonError,
    mutation,
    closeDecision,
    t,
    translationKey,
  } = state;
  return (
    <Stack>
      <Text>{t(`${translationKey}.confirm`, { name: selected?.business_name })}</Text>
      {decision === "reject" && (
        <Textarea
          label={t(`${translationKey}.reason`)}
          required
          maxLength={500}
          value={reason}
          error={reasonError ? t(`${translationKey}.reasonRequired`) : undefined}
          onChange={(e) => {
            setReason(e.currentTarget.value);
            setReasonError(false);
          }}
        />
      )}
      <Group justify="flex-end">
        <Button variant="default" disabled={mutation.isPending} onClick={closeDecision}>
          {t(`${translationKey}.cancel`)}
        </Button>
        <Button
          loading={mutation.isPending}
          onClick={() => {
            if (!selected || !decision) return;
            if (decision === "reject" && !reason.trim()) {
              setReasonError(true);
              return;
            }
            mutation.mutate({ application: selected, action: decision });
          }}
        >
          {decision && t(`${translationKey}.${decision}`)}
        </Button>
      </Group>
    </Stack>
  );
}

export function PartnerApplications() {
  const state = usePartnerApplications();
  return <ReviewPage {...state} />;
}
