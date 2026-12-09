/**
 * Feature quiz for the Electoral Divisions of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_ELECTORAL_DIVISION_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${IRELAND_ELECTORAL_DIVISION_QUESTIONS.length.toLocaleString()} Electoral Divisions (EDs) of Ireland. ` +
  `Electoral Divisions are small geographic areas used for census and statistical purposes. ` +
  `Duplicate names are distinguished using their parent areas and, where necessary, administrative identifiers. ` +
  `Groupings within modern administrative areas are based on greatest geographic overlap and may not follow exact boundaries.`;

export const irelandElectoralDivisionsQuiz: FeatureQuiz = {
  id: "ireland-electoral-divisions",
  name: "Electoral Divisions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ireland-electoral-divisions",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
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
      {
        property: "municipal_district",
        label: "Municipal District",
        valueType: "string",
      },
      {
        property: "local_electoral_area",
        label: "Local Electoral Area",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: IRELAND_ELECTORAL_DIVISION_QUESTIONS,
};
