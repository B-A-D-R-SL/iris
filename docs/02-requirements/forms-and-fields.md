<!-- AI contribution: 50% or more AI-generated -->

# Forms and fields

Every form in Iris, field by field. **Field** is the name used in the API and the database; it is also the layer name in the Figma wireframes. Labels are the exact text shown on screen (French first, English second). The back end validates every field and is the authority. The front end checks only some fields for quick feedback (required fields and formats); where a form leaves a limit to the server, the section says so.

Release 1 status (checked against `main` at `c13fc04`, November 17, 2026): this page also describes designed behaviour that is not built yet. Each such part is marked **Not built in Release 1**. Later implemented additions name their story and release.

This page publishes the **partner application**, **store** and **listing** forms (SET-11, #402), and the **walk-in registration** form (US-17, #461). French text comes from the [wireframes](https://www.figma.com/design/mxXyzEOGl4nuDVdYeoRNPA/Wireframes); English text follows the [glossary](../01-project/glossary.md).

## Shared rules

Field types:

| Type | Format and validation | Stored as |
| --- | --- | --- |
| `name` | 1 to 100 characters, letters, spaces, apostrophes and hyphens; trimmed | text |
| `email` | Valid address, at most 254 characters, lowercase | text |
| `phone` | Canadian number, 10 digits, shown as (514) 555-0123 | text in E.164, for example `+15145550123` |
| `postal_code` | Canadian format `A1A 1A1` (space optional when typing) | text, uppercase with one space |
| `url` | Web address; `https://` added if missing | text |
| `date` | Calendar picker; shown and typed as YYYY-MM-DD | date |
| `time` | 24-hour clock, HH:MM | combined with a date into a date-time |
| `money` | Dollars and cents, 0 or more, at most 2 decimals; shown as `0,00 $` in French | integer cents |

Phone input accepts ten national digits, an optional leading `1` or `+1`, and
spaces, parentheses, periods and hyphens. The national number starts with 2–9;
other country prefixes, extensions, letters and extra digits are refused.
Postal input ignores case and whitespace and preserves US-17's Unicode
compatibility/accent folding before checking Canadian letters and ASCII digits.
Letters D, F, I, O, Q and U are excluded; W and Z cannot be first. Postal
punctuation and extra characters are refused. Formatting never truncates invalid
input into a different valid value. Requiredness remains specific to each field.
The backend rules live in `modules.common.domain.contact`; both languages test
the cases in `mock-data/validation/contact-values.json` (FIX-14).

On every form:

- A line at the top says "Tous les champs sont obligatoires, sauf ceux marqués « facultatif ». / All fields are required unless marked “optional”." Optional labels end with « (facultatif) / (optional) ».
- Long text fields show a character counter, for example `0 / 300`.
- Errors appear under each field after the user taps the main button. An alert at the top counts them ("Vérifiez 4 champs / Check 4 fields") and focus moves to it. Values already typed are kept.
- Error messages are short and say how to fix the value.

## Address fields

Used by the partner application, the store form and the walk-in registration.

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `street_number` | Numéro civique | Street number | text | Yes | 1 to 10 characters, digits with an optional letter or fraction, for example `1234` or `1234A` |
| `street_name` | Rue | Street | text | Yes | 2 to 120 characters, for example `rue Saint-Denis` |
| `unit` | App. | Apt. | text | No | At most 10 characters |
| `city` | Ville | City | text | Yes | At most 80 characters. Default `Montréal` on the partner and walk-in forms |
| `postal_code` | Code postal | Postal code | postal_code | Yes | May be outside Montréal |

**What the server actually checks (Release 1).** The table above is the design.
The three forms do not share one address validator yet:

| Form | Server code | Street number | Street name | City | Postal code |
| --- | --- | --- | --- | --- | --- |
| Partner application | `backend/modules/stores/api/serializers.py`, pattern `STREET_NUMBER_PATTERN` in `stores/models.py` | `^\d{1,8}(?:[A-Za-z]\| ?\d/\d)?$` (for example `1234A`, `12 1/2`) | 2 to 120 | 1 to 80 | Canadian format |
| Walk-in registration | `backend/modules/households/api/serializers.py` (`AddressInputSerializer`) | `^\d{1,8}[a-zA-Z]?(?:[/\-]\d{1,3})?$`, at most 10 (for example `1234A`, `12-3`) | 2 to 120 | 1 to 80; province fixed to `QC` | Canadian format |
| Store edit (admin) | `backend/modules/stores/api/staff_store_serializers.py` and the `Store` model | Required, at most 10 characters, **no format check** | Required, at most 120 (no minimum of 2) | Required, at most 80 | Canadian format |

All three use the shared postal-code rule (`modules.common`), and `unit` is at
most 10 characters everywhere.

## Partner application form

Public page **Devenir partenaire / Become a partner** (`/partner/apply`). No account is needed. Rate limit: 5 submissions per hour per IP address. Wireframes: Partner page, flow P1.

The form has four groups: **Votre entreprise / Your business**, **Adresse / Address**, **Personne-ressource / Contact person** and **Vos dons / Your donations**.

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `business_name` | Nom de l’entreprise | Business name | text | Yes | 2 to 150 characters |
| `business_type` | Type d’entreprise | Business type | choice (drop-down) | Yes | `grocery` (Épicerie / Grocery), `supermarket` (Supermarché / Supermarket), `bakery` (Boulangerie / Bakery), `restaurant` (Restaurant), `cafe` (Café), `convenience_store` (Dépanneur / Convenience store), `pharmacy` (Pharmacie / Pharmacy), `farm_producer` (Ferme ou producteur / Farm or producer), `community_organization` (Organisme communautaire / Community organization), `other` (Autre / Other) |
| `neq` | Numéro d’entreprise du Québec (NEQ) | Quebec enterprise number (NEQ) | text | No | Exactly 10 digits |
| `website` | Site Web | Website | url | No | |
| `street_number`, `street_name`, `unit`, `city`, `postal_code` | see [Address fields](#address-fields) | | | Yes except `unit` | |
| `contact_first_name` | Prénom | First name | name | Yes | |
| `contact_last_name` | Nom de famille | Last name | name | Yes | |
| `contact_role` | Fonction | Role | text | No | At most 100 characters, for example "propriétaire, gérant·e" |
| `contact_email` | Courriel | Email address | email | Yes | Becomes the store manager’s sign-in. Help text: "Si votre demande est acceptée, ce courriel servira à vous connecter. / If your application is accepted, you will use this email to sign in." |
| `contact_phone` | Téléphone | Phone number | phone | Yes | |
| `goods_categories` | Types de produits offerts | Types of goods offered | multi-choice (chips) | Yes | At least one active [category](#categories). Help text: "Choisissez au moins un type. / Choose at least one type." |
| `expected_frequency` | Fréquence prévue des dons | Expected donation frequency | choice (chips) | Yes | `daily` (Chaque jour / Daily), `weekly` (Chaque semaine / Weekly), `monthly` (Chaque mois / Monthly), `occasional` (À l’occasion / Occasionally) |
| `opening_hours` | Heures d’ouverture | Opening hours | long text | Yes | At most 300 characters, for example "lun-ven 9 h-18 h, sam 10 h-16 h" |
| `message` | Message | Message | long text | No | At most 1,000 characters |
| `consent_contact` | J’accepte que B.A.D.R. communique avec moi au sujet de cette demande. | I agree that B.A.D.R. may contact me about this application. | checkbox | Yes | Followed by "Vos renseignements servent seulement à traiter cette demande. / Your information is used only to process this application." and a link to the privacy policy |

Button: **Envoyer ma demande / Send my application**.

After sending:

- A confirmation screen is shown, and the contact gets the email `partner_application_received`. Admins see the application in the staff area.
- While an application from the same `contact_email` is `submitted`, a second one is refused (see the last row of the table below).

Error messages:

| Field | Français | English |
| --- | --- | --- |
| `business_name` | Entrez le nom de l’entreprise (2 à 150 caractères). | Enter the business name (2 to 150 characters). |
| `neq` | Le NEQ compte exactement 10 chiffres. Vous pouvez aussi laisser ce champ vide. | The NEQ has exactly 10 digits. You can also leave this field empty. |
| `postal_code` | Entrez un code postal comme H2X 1Y4. | Enter a postal code like H2X 1Y4. |
| `contact_email` | Entrez un courriel comme nom@exemple.ca. | Enter an email like name@example.ca. |
| `goods_categories` | Choisissez au moins un type de produits. | Choose at least one type of goods. |
| `consent_contact` | Cochez cette case pour envoyer la demande. | Tick this box to send the application. |
| Alert at the top | **Vérifiez {n} champs.** Les champs à corriger sont indiqués plus bas. Ce que vous avez déjà rempli est conservé. | **Check {n} fields.** The fields to fix are shown below. What you already filled in is kept. |
| Application already open | **Une demande est déjà en cours.** Une demande faite avec {email} attend déjà une réponse de B.A.D.R. Vous n’avez rien d’autre à faire : nous vous écrirons par courriel. | **An application is already in progress.** An application made with {email} is already waiting for an answer from B.A.D.R. You have nothing else to do: we will write to you by email. |

## Store form

Admins edit the fields below on `/staff/stores/{id}` (US-14); status changes use the separate confirmation actions. Store managers edit only phone, email, opening hours and pickup instructions on their [own store profile](#manager-store-profile-us-15). Wireframes for the admin form: Staff page, W7 · Manage stores (S27 list, S28 edit, S29 deactivate dialog). Rules BR-STORE-001 to BR-STORE-006 are in [business-rules.md](business-rules.md#store-administration-us-14).

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `name` | Nom du commerce | Store name | text | Yes | 2 to 150 characters |
| `street_number`, `street_name`, `unit`, `city`, `postal_code` | see [Address fields](#address-fields) | | | Yes except `unit` | |
| `phone` | Téléphone | Phone number | phone | Yes | |
| `email` | Courriel | Email address | email | Yes | The store's contact address; never the store manager's sign-in email. Valid address, at most 254 characters; manager profile edits trim and lowercase it |
| `opening_hours` | Heures d’ouverture | Opening hours | weekly schedule | Yes | For all seven days: an opening and closing time typed in 24-hour HH:MM ("2000" becomes 20:00), closing after opening, or "Fermé / Closed". At least one open day. Hours copied as free text from a partner application remain read-only notes; the screen requires a valid grid for its first save |
| `pickup_instructions` | Instructions pour la cueillette | Pickup instructions | text | No | At most 300 characters, for example "Porte arrière, sonnez / Back door, ring the bell" |
| `is_active` | Statut (Actif / Désactivé) | Status (Active / Deactivated) | toggle | Admins only | Not for the B.A.D.R. store. Saving a changed status opens a confirmation that requires a reason (Motif / Reason, at most 500 characters, no personal details). Deactivating cancels open listings and emails the households that reserved; reactivating restores nothing |

Fields changed but not saved show "*" after their label, and a notice at the top says so until the changes are saved or put back. The save sends only the changed fields.

### Manager store profile (US-15)

Release 2 adds `/store/profile`, for active store managers with an assigned store
only. Name and address are displayed read-only with guidance to contact an admin
for changes. The store's status is read-only too. A manager can maintain the
profile of a deactivated store; editing it does not reactivate the store.

The four editable fields reuse the labels and validation above: required phone
and contact email, weekly opening hours, and optional pickup instructions (at
most 300 characters; blank is saved as `null`). Phone input follows the shared
Canadian normalization rules; contact email is trimmed and lowercased without
changing the account's sign-in address. Inherited schedule notes cannot be edited.

The first screen save requires all seven days and at least one open day, including
when the saved profile has only free-text notes or no hours yet. Later saves send
only changed fields; submitting `opening_hours` still sends the complete week.
The API also permits contact-only partial changes without setting the schedule.
Save failures show translated errors. A successful save resets the unsaved-change
markers. A successful profile refresh updates a pristine form and preserves an
active draft. Cancel restores the latest confirmed profile. If the schedule has
changed on the server, the form keeps the draft while the manager refreshes the
profile and reviews the newer hours. A refused profile read hides the form.
See BR-STORE-007 and the [profile API](../03-design/api.md#own-store-profile-us-15).

### Store team (US-06)

The **Équipe / Team** screen at `/store/team` is for active managers with an
assigned store. It lists active staff and managers and pending team invitations
for that store. Managers can resend or cancel a pending invitation, including
one for a manager role, and remove eligible staff members.

| Field | Français | English | Validation |
| --- | --- | --- | --- |
| `first_name` | Prénom | First name | Required, trimmed, at most 100 characters |
| `last_name` | Nom de famille | Last name | Required, trimmed, at most 100 characters |
| `email` | Courriel | Email address | Required, valid address, at most 254 characters |
| `role` | Rôle | Role | Required, chosen from the roles returned by the team API |
| `language` | Langue du courriel d’invitation | Invitation email language | Optional, French or English. Defaults to the manager's saved language. |

The invitation form keeps the values on refusal and shows translated validation
errors. The pending list shows the address, invited role, expiry and known
delivery state. An immediate failure shows that the link was created and the
email failed, with a path to retry. The recipient appears in the active team
after accepting the link. The removal confirmation explains that sign-in is
disabled. To restore a staff account, invite its confirmed email again as staff
at the same store. The recipient sets a new password with the new link.
See [BR-TEAM-001 to BR-TEAM-004](business-rules.md#own-store-team-us-06-release-2)
and the [team API](../03-design/api.md#own-store-team-us-06).

## Listing form

One phone screen (`/store/listings/new`) to post a listing (US-33). The design also uses this form to edit and repost a listing (wireframes: Store page, flows S1, S3 and S5); **editing and reposting are not built in Release 1**, and there is no "My listings" screen or listing edit API.

Defaults: pickup today 16:00 to 18:00, quantity 1, unit `item`, 1 per household.

**Validation in Release 1.** The front end (`frontend/src/areas/store/pages/newListingForm.ts`) checks only that required fields are filled and well formed: photo type, title, category, whole numbers for quantity, maximum per household and value, valid times, and a best-before date for food. The limits in the table (title length, 1 to 999, 1 to 10, pickup timing, value range, best-before margin, prohibited categories) are checked **only by the server**; its 400 messages appear under the matching fields.

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `photo` | Photo | Photo | image | No | JPG or PNG up to 5 MB, resized to 1280 px. Button "Prendre ou choisir une photo / Take or choose a photo" |
| `title` | Titre | Title | text | Yes | 2 to 80 characters, for example "Pains de la veille" |
| `category` | Catégorie | Category | choice (bottom sheet) | Yes | Active [categories](#categories), food first. Categories on the prohibited list (setting `listing_safety`) are not offered. Prohibited items have no category; the sheet links to their list ("Voir la liste / See the list", a placeholder until that list exists) |
| `description` | Description | Description | long text | No | At most 500 characters |
| `quantity` | Quantité | Quantity | integer (stepper) | Yes | 1 to 999. Help text: "De 1 à 999 / From 1 to 999" |
| `unit` | Unité | Unit | choice (segmented) | Yes | `item` (Article / Item), `bundle` (Lot / Bundle) |
| `max_per_household` | Maximum par foyer | Maximum per household | integer (stepper) | Yes | 1 to 10. Help text: "De 1 à 10. Un foyer peut réserver jusqu’à ce nombre. / From 1 to 10. A household can reserve up to this number." |
| Pickup day (screen only) | Jour | Day | choice (chips) | Yes | Aujourd’hui / Today, Demain / Tomorrow, Autre date / Other date (date picker). Combined with the times below |
| `pickup_start` | Début | Start | time | Yes | Under the heading **Cueillette / Pickup**. No earlier than now, no later than 7 days ahead. Stored as a date-time |
| `pickup_end` | Fin | End | time | Yes | 30 minutes to 12 hours after the start. Stored as a date-time. Help text under both times: "De 30 min à 12 h, au plus 7 jours à l’avance. / 30 min to 12 h, at most 7 days ahead." |
| Place (screen only) | Lieu | Place | read-only | | The store’s address, from the store form. Help text: "L’adresse de votre commerce. / Your business’s address." |
| `best_before` | Meilleur avant | Best before | date | Food categories | Hidden until a food category is chosen. On or after the pickup end date (margin 0 days, setting). Help text: "Pour les aliments : le jour de la fin de la cueillette ou après. / For food: the day the pickup ends or later." |
| `estimated_value` | Valeur estimée | Estimated value | money | No | $0 to $1,000, **per unit**. If empty, the category default per unit applies (saved as empty, `null`; BR-LIST-006). Hint under the field: « Par unité. Laissez vide pour utiliser la valeur de la catégorie : {montant} par unité. » / "Per unit. Leave empty to use the category value: {amount} per unit." |
| `safe_and_allowed` | Je confirme que ces produits sont sécuritaires et permis. | I confirm these goods are safe and allowed. | checkbox | Yes, on every post | Stored with who and when. Link: "Voir la liste des produits interdits / See the list of prohibited items" (a placeholder until that list exists) |

Button: **Publier l’offre / Publish listing**, fixed at the bottom of the phone screen. In Release 1, after publishing the store stays on the same screen: the form is cleared and a notice at the top says "Listing published" with the title (`useNewListingMutation.ts`). The design's landing on **Mes offres / My listings** is **not built in Release 1**.

The two subsections below (Edit and Repost) are the design only: **not built in Release 1**.

**Edit (S3).** Same form, pre-filled, with a back arrow. Button: **Enregistrer les modifications / Save changes**. Rules:

- The quantity can’t go below the units already reserved. When there are reservations, an info alert says so before any change: "**{n} réservations en cours.** La quantité ne peut pas descendre sous {n}. Les foyers qui ont réservé gardent leur code. / **{n} reservations in progress.** The quantity can’t go below {n}. Households who reserved keep their code."
- Each change is written to the audit log with who and when.

**Repost (S5).** Opens the form from an ended listing. Every field is copied except the day, the times, the best-before date and the safety box (left empty and unticked). An info alert says what is left to do: "**Copiée de « {title} ».** Choisissez le jour et les heures, puis cochez la confirmation. / **Copied from “{title}”.** Choose the day and times, then tick the confirmation." Publishing creates a new listing; the old one stays under the ended listings.

Error messages:

| Field | Français | English |
| --- | --- | --- |
| `title` | Entrez un titre de 2 à 80 caractères. | Enter a title of 2 to 80 characters. |
| `pickup_end` | La cueillette dure de 30 min à 12 h. | The pickup lasts 30 min to 12 h. |
| `category` (prohibited) | Cette catégorie ne peut pas être publiée. Choisissez-en une autre. | This category can't be posted. Choose another one. |
| `best_before` | Choisissez le {date} ou après (fin de la cueillette). | Choose {date} or later (end of pickup). |
| `best_before` (missing, food) | Entrez une date de meilleur avant. Elle est obligatoire pour les aliments. | Enter a best-before date. It is required for food. |
| `safe_and_allowed` | Cochez cette case pour publier. | Tick this box to publish. |
| `quantity` (edit, not built) | Entrez {n} ou plus : {n} articles sont déjà réservés. | Enter {n} or more: {n} items are already reserved. |
| Alert at the top | **Vérifiez {n} champs.** Les champs à corriger sont indiqués plus bas. | **Check {n} fields.** The fields to fix are shown below. |
| Alert at the top (edit, quantity too low; not built) | **Quantité trop basse.** Il y a déjà {n} articles réservés. Entrez {n} ou plus, ou annulez l’offre. | **Quantity too low.** {n} items are already reserved. Enter {n} or more, or cancel the listing. |

## Walk-in registration form

Staff page **Inscription en personne / Walk-in registration** (`/staff/walk-in`, resumed at `/staff/walk-in/{id}`), for intake workers and admins. An intake worker registers a household that comes to the office in person (US-17, #461). Wireframes: Staff page, flow W3 (layout only; the fields are the ones below).

Active intake workers and admins share non-anonymized walk-in files, including files created by another worker and unassigned files. `created_by` records who started the file; it does not restrict access.

Four steps: **Personne responsable / Account holder**, **Adresse / Address**, **Membres du foyer / Household members**, **Vérification / Review**. "Continuer / Continue" checks the step and saves the draft; "Enregistrer le brouillon / Save draft" saves it and shows what is still missing. The file stores who created it and when.

### Step 1: account holder

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `first_name` | Prénom | First name | name | Yes | |
| `last_name` | Nom de famille | Last name | name | Yes | |
| `date_of_birth` | Date de naissance | Date of birth | date | Yes | Holder is 18 or older; at most 120 years ago |
| `email` | Courriel | Email address | email | No | Help text: without an email, the household is served only at the counter and gets no online access |
| `phone` | Téléphone | Phone number | phone | Yes | |
| `preferred_language` | Langue de communication | Preferred language | choice | Yes | `fr` (Français), `en` (English); default `fr`; used for emails |
| `identity_checked_in_person` | Pièce d'identité avec photo vérifiée en personne | Photo ID checked in person | checkbox | Yes to continue | Nothing about the ID is stored; the staff member and the time are recorded |
| `consent_data_processing` | J'accepte que B.A.D.R. utilise ces renseignements pour vérifier mon admissibilité | I agree that B.A.D.R. uses this information to check my eligibility | checkbox | Yes to continue | Staff read the notice aloud; the person agrees verbally. The time and the text version are stored |

The ID check and the consent may wait in a draft, but are required to continue.

### Step 2: address

The [address fields](#address-fields), with these differences: the unit label is "Appartement / Apartment / unit", and **Province / Province** is shown read-only as `QC`. The address may wait in a draft; once started, every required field is checked.

### Step 3: household members

The holder is person 1 automatically. "Ajouter une personne / Add a person" adds a row. The household limit comes from `household_size.max_people`; the seed default is 15 people, including the holder.

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `first_name` | Prénom | First name | name | Yes | |
| `last_name` | Nom de famille | Last name | name | Yes | |
| `date_of_birth` | Date de naissance | Date of birth | date | Yes | Not in the future; at most 120 years ago |
| `relation` | Lien avec la personne responsable | Relation to the account holder | choice (drop-down) | Yes | `spouse_partner` (Conjoint·e / Spouse or partner), `child` (Enfant / Child), `parent` (Parent), `sibling` (Frère ou sœur / Sibling), `grandparent` (Grand-parent / Grandparent), `grandchild` (Petit-enfant / Grandchild), `other_relative` (Autre membre de la famille / Other relative), `other` (Autre / Other) |

### Step 4: review

A summary of the three steps, each with "Modifier / Edit". Notices of assessment and approval come next (US-18).

### Notices of assessment (walk-in, US-18)

Staff page **Avis de cotisation / Notices of assessment** (`/staff/walk-in/{id}/notices`), opened from "Draft saved". One card per member aged 18 or older (BR-DOC-007), titled with the member's name. Each card is sent on its own (`POST /api/staff/households/{id}/notices/`); recording a new one replaces the current notice (BR-DOC-005). Notices already saved are loaded when the page opens (`GET /api/staff/households/{id}/notices/`), so a reload or a return from the file keeps them.

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `did_not_file` | Cette personne n'a pas produit de déclaration de revenus | This person did not file a tax return | checkbox | No | Hides the notice fields; the file goes to review |
| `did_not_file_reason` | Expliquez pourquoi | Explain why | text | If `did_not_file` | 1 to 500 characters after trimming (BR-DOC-003) |
| `file` | Avis de cotisation de Revenu Québec | Revenu Québec notice of assessment | file | Yes, unless `did_not_file` | "Photographier l'avis / Take a photo of the notice" opens the rear camera (`capture="environment"`); or choose a JPG, PNG or PDF of 10 MB or less (BR-DOC-004) |
| `tax_year` | Année d'imposition | Tax year | year | Yes, unless `did_not_file` | 2000 to last year (BR-DOC-002) |
| `total_income_cents` | Revenu total (ligne 199) | Total income (line 199) | money | Yes, unless `did_not_file` | 0 to 500,000 $ |
| `name_on_notice` | Nom sur l'avis | Name on the notice | name | Yes, unless `did_not_file` | Compared with the member at approval |
| `postal_code_on_notice` | Code postal sur l'avis | Postal code on the notice | postal_code | Yes, unless `did_not_file` | Compared with the address at approval |
| `notice_date` | Date de l'avis | Notice date | date | Yes, unless `did_not_file` | After December 31 of the tax year, not after today (BR-DOC-002) |
| `seen_in_person` | Avis vu en personne | Notice seen in person | checkbox | No | Unticked sends the file to review |

The page header reads "Avis et décision · {name}", with the member number, the channel and the visit date, the file's status badge and an adults / dependants count. Each card is titled "Adulte 1 · {name}", followed by "(personne responsable / responsible person)" for the holder.

Below the cards, **Résumé pour la décision / Decision summary** lists each adult (to record, notice recorded, not seen in person, did not file), the household size, the total household income and the low-income threshold, and says whether the file is ready for a decision or will go to review. Those numbers and the ready / review answers come from `GET /api/staff/households/{id}/decision-summary/`; the screen does not work them out. The steps are:

1. **Soumettre le dossier / Submit the file** is enabled once every adult has a notice or a reason and no saved notice is being replaced ("Remplacer cet avis / Replace this notice" disables it until the new notice is saved or cancelled, and submitting disables replacing). Submitting runs the duplicate check and locks the notices. A possible duplicate sends the file to review (BR-DUP-002).
2. **Approuver pour {n} mois / Approve for {n} months** appears for a submitted file (*n* from `file_validity.approved_months`; it reads **Approuver le dossier / Approve the file** when the file would not be approved). Above it, the summary says whether the household is eligible. It opens a confirmation, "Approuver ce dossier ? / Approve this file?", which shows the date the file would be valid until, because approval is final and emails an invitation when the household gave an email address. **Confirmer l'approbation / Confirm approval** asks the server to decide.
3. The answer shows "Dossier approuvé jusqu'au … / File approved until …", "Dossier refusé / File rejected" or "Dossier envoyé en révision / File sent to review", with each reason in plain words. A file in review has no approve action: approving it again could not change the outcome.

An approved file then shows the **Compte Iris / Iris account** card below the summary (see the next section). When the email already has an account, the approval says no email was sent and asks staff to check the person's ID, then link the account in that card.

### Iris account card (staff, US-93)

Shown on `/staff/households/:id` and under an approved walk-in decision. The state comes from the `account` block of `GET /api/staff/households/{id}/`; the screen shows it and decides nothing.

| State | What the card says | Action |
| --- | --- | --- |
| `linked` | The household's Iris account is linked to this file; online access follows the file's status (an approved, unexpired file can browse and reserve). | None |
| `invited` | An invitation to choose a password was sent to the file's email; once they choose it, the household can browse and reserve while the file is approved. | **Envoyer une nouvelle invitation / Send a new invitation** (help: use it if the email didn't arrive or the link expired; the previous link stops working). |
| `can_link` | An Iris account already uses the file's email and is not linked yet. | **Lier ce compte / Link this account** opens "Lier le compte Iris à ce dossier / Link the Iris account to this file". |
| `cannot_link` | Why the account can't be linked: a staff or store account, a deactivated account, or an account already linked to another household. | None |
| `no_email` | No email on file: the household is served at the counter; an online account is optional. | None |
| `not_applicable` | The card is hidden (not an approved walk-in file and no linked account). | — |

The link confirmation shows "Personne responsable au dossier / Holder on the file: {name}" and "Nom sur le compte / Name on the account: {name}", and asks staff to check the person's ID.

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `identity_confirmed` | J'ai vérifié la pièce d'identité et ce compte appartient à cette personne. | I checked the person's ID and this account belongs to them. | checkbox | Yes | Must be ticked; the **Lier ce compte / Link this account** button stays disabled until it is, and the API refuses `false` or a missing value. |

A refusal from the server (for example, the account was linked to another household in the meantime) is shown in the confirmation in the request's language.

## Categories

Used by `goods_categories` (partner application) and `category` (listing). Seed file: `backend/modules/categories/data/categories.yaml`. Admins can add, rename or deactivate categories (US-35).

### Category form (admins, `/staff/categories`)

| Field | Français | English | Type | Required | Rules |
| --- | --- | --- | --- | --- | --- |
| `code` | Code | Code | text | Yes | Lowercase letters, digits and `_`, starting with a letter; at most 64 characters; unique; read-only after creation |
| `name_fr` | Nom en français | Name in French | text | Yes | 1 to 150 characters |
| `name_en` | Nom en anglais | Name in English | text | Yes | 1 to 150 characters |
| `is_food` | Catégorie alimentaire | Food category | checkbox | No | Food listings need a best-before date |
| `default_value_cents` | Valeur par défaut | Default value | money | Yes | From 0 to the listing value limit (rule setting `listing_posting`, $1,000 by default) |
| `is_active` | Active / Inactive | Active / Inactive | status | — | New categories are active. « Désactiver / Deactivate » asks for confirmation; « Réactiver / Reactivate » does not. There is no delete. |

| Code | Français | English | Food |
| --- | --- | --- | --- |
| `fruits_vegetables` | Fruits et légumes | Fruits and vegetables | Yes |
| `bakery` | Boulangerie | Bakery | Yes |
| `dairy_eggs` | Produits laitiers et œufs | Dairy and eggs | Yes |
| `meat_fish` | Viandes et poissons | Meat and fish | Yes |
| `prepared_meals` | Plats préparés | Prepared meals | Yes |
| `dry_goods` | Épicerie sèche | Dry goods | Yes |
| `canned_goods` | Conserves | Canned goods | Yes |
| `frozen` | Surgelés | Frozen food | Yes |
| `beverages` | Boissons | Beverages | Yes |
| `baby_food` | Alimentation pour bébé | Baby food | Yes |
| `hygiene` | Hygiène personnelle | Personal hygiene | No |
| `household_cleaning` | Produits ménagers | Household cleaning | No |
| `baby_care` | Soins pour bébé | Baby care | No |
| `clothing` | Vêtements | Clothing | No |
| `school_supplies` | Fournitures scolaires | School supplies | No |
| `other` | Autre | Other | No |
