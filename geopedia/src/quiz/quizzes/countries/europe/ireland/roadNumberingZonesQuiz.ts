/**
 * Feature quiz for learning Ireland's regional road numbering zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_ROAD_NUMBERING_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn Ireland's ${IRELAND_ROAD_NUMBERING_ZONE_QUESTIONS.length} regional road numbering zones. ` +
  `Three-digit regional roads beginning with R1 through R7 generally follow geographic numbering patterns, ` +
  `making their numbers useful for identifying regions in GeoGuessr. ` +
  `The boundaries are approximated using OpenStreetMap road data. ` +
  `R8xx and R9xx roads are excluded from the zone calculations.`;

export const irelandRoadNumberingZonesQuiz: FeatureQuiz = {
  id: "ireland-road-numbering-zones",
  name: "Regional Road Numbering Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "ireland-road-numbering-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: IRELAND_ROAD_NUMBERING_ZONE_QUESTIONS,
};
