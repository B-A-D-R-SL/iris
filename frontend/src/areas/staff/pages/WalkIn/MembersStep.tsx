// AI contribution: 50% or more AI-generated
import { Button, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { IconPlus, IconTrash } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";

import { DateField, FieldError, TextField } from "../../../../shared/forms";
import { SelectField } from "./SelectField";
import classes from "./WalkIn.module.css";
import { RELATIONS, emptyMember, relationKey, type WalkInFormValues } from "./walkInForm";

type MembersStepProps = {
  form: UseFormReturnType<WalkInFormValues>;
  /** The server's household limit, holder included (BR-HH-001); null when it is unavailable. */
  maxPeople: number | null;
};

type MemberCardProps = Omit<MembersStepProps, "maxPeople"> & {
  index: number;
};

const membersKey = "household.registrationMembers";

const nameFields = ["firstName", "lastName"] as const;

/** Edit household members using the shared form state and field-error presentation. */
export function MembersStep({ form, maxPeople }: MembersStepProps) {
  const { t } = useTranslation();

  const { members, firstName, lastName } = form.values;
  const holderName = `${firstName} ${lastName}`.trim();

  return (
    <Stack gap="md">
      <Text>{t("staff.walkIn.holderIsPersonOne", { name: holderName })}</Text>

      {members.length === 0 && <Text c="dimmed">{t("staff.walkIn.noOtherPeople")}</Text>}

      {members.map((member, index) => (
        <MemberCard key={member.key} form={form} index={index} />
      ))}

      {typeof form.errors.members === "string" && <FieldError>{form.errors.members}</FieldError>}

      <AddPersonButton form={form} maxPeople={maxPeople} />
    </Stack>
  );
}

/** One other person: their number (the holder is person 1), fields and a remove button. */
function MemberCard({ form, index }: MemberCardProps) {
  const { t } = useTranslation();

  const number = index + 2;
  const titleId = `${form.values.members[index].key}-title`;

  return (
    <section className={classes.member} aria-labelledby={titleId}>
      <Group justify="space-between" mb="sm">
        <Title order={3} id={titleId} className={classes.memberTitle}>
          {t("staff.walkIn.personNumber", { number })}
        </Title>

        <Button
          variant="subtle"
          leftSection={<IconTrash size={18} stroke={2} aria-hidden />}
          onClick={() => form.removeListItem("members", index)}
        >
          {t("staff.walkIn.removePerson", { number })}
        </Button>
      </Group>

      <MemberFields form={form} index={index} />
    </section>
  );
}

/** First and last name, date of birth and relation to the holder. */
function MemberFields({ form, index }: MemberCardProps) {
  const { t } = useTranslation();

  const path = `members.${index}`;

  const relationOptions = RELATIONS.map((relation) => ({
    value: relation,
    label: t(`${membersKey}.relations.${relationKey(relation)}`),
  }));

  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
      {nameFields.map((name) => (
        <TextField
          key={name}
          {...form.getInputProps(`${path}.${name}`)}
          label={t(`${membersKey}.${name}`)}
          autoComplete="off"
        />
      ))}

      <DateField
        {...form.getInputProps(`${path}.dateOfBirth`)}
        label={t(`${membersKey}.dateOfBirth`)}
      />

      <SelectField
        {...form.getInputProps(`${path}.relation`)}
        label={t(`${membersKey}.relation`)}
        data={relationOptions}
      />
    </SimpleGrid>
  );
}

/**
 * Adds an empty person; turned off, with a note, once the household reaches the
 * server's limit. Without a limit it stays on, and the server refuses the save.
 */
function AddPersonButton({ form, maxPeople }: MembersStepProps) {
  const { t } = useTranslation();

  const isFull = maxPeople !== null && form.values.members.length + 1 >= maxPeople;

  return (
    <div>
      <Button
        variant="outline"
        leftSection={<IconPlus size={18} stroke={2} aria-hidden />}
        disabled={isFull}
        onClick={() => form.insertListItem("members", emptyMember())}
      >
        {t("staff.walkIn.addPerson")}
      </Button>

      {isFull && (
        <Text size="sm" c="dimmed" mt={4}>
          {t("staff.walkIn.maxPeople", { max: maxPeople })}
        </Text>
      )}
    </div>
  );
}
