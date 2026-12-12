import type { components, operations } from "./api-schema";

type Schemas = components["schemas"];
export type Job = Schemas["JobResponse"];
export type JobStatus = Job["status"];
export type JobDetail = Schemas["JobDetail"];
export type JobList = Schemas["JobList"];
export type Track = Schemas["TrackResponse"];
export type Daily = Schemas["Daily"];
export type Overview = Schemas["Overview"];
export type LocalSession = Schemas["LocalSession"];
export type Account = Schemas["Account"];
export type Health = Schemas["Health"];

type OverviewQuery = NonNullable<operations["overview_api_overview_get"]["parameters"]["query"]>;
export type Filters = { [K in keyof OverviewQuery]?: NonNullable<OverviewQuery[K]> };
