/**
 * Feature quiz for learning Iceland's road numbering zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { ICELAND_ROAD_NUMBERING_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn Iceland's ${ICELAND_ROAD_NUMBERING_ZONE_QUESTIONS.length} road numbering zones. ` +
  `Roads beginning with digits 2 through 9 generally follow geographic numbering patterns, ` +
  `making their numbers useful for identifying regions in GeoGuessr. ` +
  `The boundaries are approximated using OpenStreetMap road data, including F-roads. ` +
  `Areas sufficiently far from numbered roads are left unassigned.`;

export const icelandRoadNumberingZonesQuiz: FeatureQuiz = {
  id: "iceland-road-numbering-zones",
  name: "Road Numbering Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "iceland-road-numbering-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: ICELAND_ROAD_NUMBERING_ZONE_QUESTIONS,
};
