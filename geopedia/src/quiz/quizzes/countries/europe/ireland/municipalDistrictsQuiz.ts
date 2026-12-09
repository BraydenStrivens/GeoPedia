/**
 * Feature quiz for the municipal districts and equivalent
 * administrative areas of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_MUNICIPAL_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${IRELAND_MUNICIPAL_DISTRICT_QUESTIONS.length} municipal districts and equivalent administrative areas of Ireland. ` +
  `This quiz includes municipal districts, borough districts, metropolitan districts, and local authority areas without municipal subdivisions. ` +
  `Many are named after towns and cities, making them useful for learning settlement locations.`;

export const irelandMunicipalDistrictsQuiz: FeatureQuiz = {
  id: "ireland-municipal-districts",
  name: "Municipal Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ireland-municipal-districts",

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
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: IRELAND_MUNICIPAL_DISTRICT_QUESTIONS,
};
