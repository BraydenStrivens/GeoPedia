/**
 * Feature quiz for the local authority areas of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_LOCAL_AUTHORITY_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${IRELAND_LOCAL_AUTHORITY_QUESTIONS.length} local authority areas of Ireland. ` +
  `These are administered by county councils, city councils, or combined city and county councils. `;

export const irelandLocalAuthoritiesQuiz: FeatureQuiz = {
  id: "ireland-local-authorities",
  name: "Local Authorities",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ireland-local-authorities",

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
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: IRELAND_LOCAL_AUTHORITY_QUESTIONS,
};
