/**
 * Administrative quiz for Belgium's provinces and
 * the Brussels-Capital Region.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { BELGIUM_PROVINCE_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${BELGIUM_PROVINCE_QUESTIONS.length - 1} provinces of Belgium and the Brussels-Capital Region. ` +
  `Names are displayed in Dutch in Flanders and French in Wallonia. ` +
  `In Brussels, differing Dutch and French names are separated by a "/" (Dutch first, French second).`;

export const belgiumProvincesQuiz: FeatureQuiz = {
  id: "belgium-provinces",
  name: "Provinces",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "belgium-provinces",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: BELGIUM_PROVINCE_QUESTIONS,
};
