import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_PLATE_CODE_QUESTIONS } from "./data/plateCodes";

const description =
  `Learn Russia's ${RUSSIA_PLATE_CODE_QUESTIONS.length} licence plate region codes (коды регионов), ` +
  `the number on the right of every plate. Some regions have several codes, e.g. 77, 97 and 99 for Moscow. ` +
  `Busier regions also use 3-digit codes, which put a 1, 2, 5, 7 or 9 in front of one of the region's 2-digit codes: ` +
  `777 is Moscow and 102 is Bashkortostan. `;

export const russiaPlateCodesQuiz: FeatureQuiz = {
  id: "russia-plate-codes",
  name: "Licence Plate Codes",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "russia-plate-codes",

  answerProperty: "plate_codes",
  answerType: "multiple",

  grouping: {
    properties: [
      {
        property: "federal_district",
        label: "Federal District",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: RUSSIA_PLATE_CODE_QUESTIONS,
};
