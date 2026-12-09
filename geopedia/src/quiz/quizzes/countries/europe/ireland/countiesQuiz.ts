/**
 * Feature quiz for the traditional counties of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_COUNTY_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${IRELAND_COUNTY_QUESTIONS.length} traditional counties of the Republic of Ireland. ` +
  `County names are commonly found on road signs, addresses, and local businesses. ` +
  `These traditional counties differ from modern local authority areas.`;

export const irelandCountiesQuiz: FeatureQuiz = {
  id: "ireland-counties",
  name: "Counties",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ireland-counties",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: IRELAND_COUNTY_QUESTIONS,
};
