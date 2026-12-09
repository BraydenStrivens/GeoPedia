/**
 * Feature quiz for the Eircode routing keys of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_EIRCODE_ROUTING_KEY_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${IRELAND_EIRCODE_ROUTING_KEY_QUESTIONS.length} Eircode routing keys of Ireland. ` +
  `The first three characters of a seven-character Eircode identify a geographic postal area, ` +
  `while the remaining four characters identify an individual address within that area. ` +
  `Eircodes can be found on business signs, advertisements, and addresses. ` +
  `Administrative groupings are based on greatest geographic overlap.`;

export const irelandEircodeRoutingKeysQuiz: FeatureQuiz = {
  id: "ireland-eircode-routing-keys",
  name: "Eircode Routing Keys",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "ireland-eircode-routing-keys",

  answerProperty: "routing_key",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "Prefix",
        valueType: "string",
      },
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
      {
        property: "county",
        label: "County",
        valueType: "string",
      },
      {
        property: "local_authority",
        label: "Local Authority",
        valueType: "string",
      },
    ],
  },

  questions: IRELAND_EIRCODE_ROUTING_KEY_QUESTIONS,
};
