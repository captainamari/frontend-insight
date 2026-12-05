import type { components } from "./schema";

export type Schema<T extends keyof components["schemas"]> = components["schemas"][T];

export type UserResponse = Schema<"UserResponse">;
export type UserListResponse = Schema<"UserListResponse">;
export type TokenResponse = Schema<"TokenResponse">;
export type LoginRequest = Schema<"LoginRequest">;
export type CreateUserRequest = Schema<"CreateUserRequest">;
export type UpdateUserRequest = Schema<"UpdateUserRequest">;
export type ResetPasswordRequest = Schema<"ResetPasswordRequest">;

export type ProjectSummary = Schema<"ProjectSummary">;
export type ProjectDetail = Schema<"ProjectDetail">;
export type ProjectListResponse = Schema<"ProjectListResponse">;
export type CreateProjectRequest = Schema<"CreateProjectRequest">;
export type UpdateProjectRequest = Schema<"UpdateProjectRequest">;

export type ModuleResponse = Schema<"ModuleResponse">;
export type CreateModuleRequest = Schema<"CreateModuleRequest">;
export type UpdateModuleRequest = Schema<"UpdateModuleRequest">;

export type PageResponse = Schema<"PageResponse">;
export type CreatePageRequest = Schema<"CreatePageRequest">;
export type UpdatePageRequest = Schema<"UpdatePageRequest">;

export type ProjectMemberResponse = Schema<"ProjectMemberResponse">;
export type AddProjectMemberRequest = Schema<"AddProjectMemberRequest">;
export type UpdateProjectMemberRequest = Schema<"UpdateProjectMemberRequest">;
