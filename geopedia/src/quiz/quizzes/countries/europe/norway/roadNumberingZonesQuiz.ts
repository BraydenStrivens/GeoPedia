/**
 * Feature quiz for learning Norway's road numbering zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_ROAD_NUMBERING_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn Norway's ${NORWAY_ROAD_NUMBERING_ZONE_QUESTIONS.length} road numbering zones. ` +
  `The first digit of most 2- and 3-digit road numbers depends on the region. ` +
  `The zones are approximated from the 3-digit roads in OpenStreetMap; ` +
  `some single- and 2-digit roads cross into other zones. `;

export const norwayRoadNumberingZonesQuiz: FeatureQuiz = {
  id: "norway-road-numbering-zones",
  name: "Road Numbering Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "norway-road-numbering-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: NORWAY_ROAD_NUMBERING_ZONE_QUESTIONS,
};
