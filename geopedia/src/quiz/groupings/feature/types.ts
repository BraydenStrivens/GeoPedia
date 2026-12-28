/**
 * Defines the shared data structures used by GeoPedia's quiz-grouping system.
 *
 * Quiz groups reduce a complete quiz to a subset of its geographic features
 * and questions.
 *
 * Every group is a set of stable feature IDs. The group editor builds that set
 * from property-group rows, individual features, and map clicks, but the
 * result is always stored as plain feature IDs.
 */

/**
 * Identifies a group by the stable IDs of the geographic features it contains.
 */
export type FeatureQuizGroupSource = {
  /** Identifies this as a feature-ID group. */
  type: "features";

  /**
   * Stable geographic feature IDs belonging to the group.
   *
   * IDs are normalized to strings before being stored.
   */
  featureIds: string[];
};

/**
 * Describes which geographic features belong to a non-full quiz group.
 */
export type QuizGroupSource = FeatureQuizGroupSource;

/**
 * Represents a user-created quiz group persisted for later reuse.
 */
export type SavedQuizGroup = {
  /** Stable unique identifier for the saved group. */
  id: string;

  /** User-facing name assigned to the group. */
  name: string;

  /** Optional user-facing description of the group. */
  description?: string;

  /** Feature IDs belonging to the group. */
  source: QuizGroupSource;
};

/**
 * Describes the group currently applied to a quiz.
 *
 * `full` represents the complete unfiltered quiz. Other values use the same
 * feature-ID definition as saved groups.
 */
export type ActiveQuizGroup =
  | {
      /** Uses every groupable geographic feature and quiz question. */
      type: "full";
    }
  | QuizGroupSource;

/**
 * Represents the concrete geographic and question subset produced after
 * resolving an active quiz group against the map's GeoJSON data.
 *
 * The map and quiz engine consume the same resolved result so visible and
 * interactive geography remains synchronized with the available questions.
 */
export type ResolvedQuizGroup = {
  /** Stable feature IDs belonging to the resolved group. */
  featureIds: ReadonlySet<string>;

  /** Distinct quiz answer values belonging to the resolved group. */
  answers: ReadonlySet<string>;
};

/**
 * Defines one GeoJSON property the group editor can use to organise features
 * into selectable rows.
 */
export type QuizGroupingProperty = {
  /** GeoJSON property used to determine group membership. */
  property: string;

  /** User-facing name of the grouping dimension. */
  label: string;

  /**
   * Shape of the grouping value stored in the GeoJSON.
   *
   * - `string` represents a single grouping value.
   * - `string-array` allows a feature to belong to multiple groups.
   * - `boolean` creates a single named group containing features
   *   whose property value is true.
   */
  valueType: "string" | "string-array" | "boolean";

  /**
   * Optional mapping from raw GeoJSON values to user-facing display labels.
   *
   * Raw values remain unchanged for group matching. When no mapping exists for
   * a value, the raw value itself is displayed.
   */
  valueLabels?: Record<string, string>;
};

/**
 * Defines the property-based grouping capabilities available to an individual
 * quiz.
 *
 * Quizzes without meaningful preset grouping properties may omit grouping
 * configuration entirely.
 */
export type QuizGroupingConfig = {
  /** GeoJSON properties the group editor can organise features by. */
  properties: QuizGroupingProperty[];
};
