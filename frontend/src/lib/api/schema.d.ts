export interface paths {
    "/health/live": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health Live
         * @description Report that the API process is running; do not contact backing services.
         */
        get: operations["health_live_health_live_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health Ready
         * @description Report readiness only when both PostgreSQL and Redis respond.
         */
        get: operations["health_ready_health_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/csrf": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Csrf Bootstrap
         * @description Create or reuse an anonymous session and return its in-memory CSRF token.
         */
        get: operations["csrf_bootstrap_auth_csrf_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/register": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Register
         * @description Register without signing in and conceal whether a normalized email already exists.
         */
        post: operations["register_auth_register_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Login
         * @description Verify credentials generically and rotate the anonymous session on success.
         */
        post: operations["login_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Current User */
        get: operations["current_user_auth_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout */
        post: operations["logout_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/logout-all": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout All */
        post: operations["logout_all_auth_logout_all_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Profile */
        patch: operations["update_profile_auth_profile_patch"];
        trace?: never;
    };
    "/auth/password": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Change Password */
        patch: operations["change_password_auth_password_patch"];
        trace?: never;
    };
    "/datasets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Datasets
         * @description List only the authenticated owner's datasets, newest first.
         */
        get: operations["list_datasets_datasets_get"];
        put?: never;
        /**
         * Create Dataset
         * @description Create a dataset and its first immutable source version from one multipart upload.
         */
        post: operations["create_dataset_datasets_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Dataset
         * @description Return one dataset and its version history after checking ownership.
         */
        get: operations["get_dataset_datasets__dataset_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Dataset
         * @description Atomically journal every source/snapshot file and cascade-delete one confirmed dataset.
         */
        delete: operations["delete_dataset_datasets__dataset_id__delete"];
        options?: never;
        head?: never;
        /**
         * Rename Dataset
         * @description Rename an owned dataset without changing its immutable versions.
         */
        patch: operations["rename_dataset_datasets__dataset_id__patch"];
        trace?: never;
    };
    "/datasets/{dataset_id}/versions/{version_id}/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Preview Dataset Version
         * @description Return a small, owner-scoped preview from a ready Parquet snapshot.
         */
        get: operations["preview_dataset_version_datasets__dataset_id__versions__version_id__preview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/versions/{version_id}/experiment-preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Preview Dataset Experiment
         * @description Build an owner-scoped, non-persistent preview for one ready dataset version.
         */
        post: operations["preview_dataset_experiment_datasets__dataset_id__versions__version_id__experiment_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/versions/{version_id}/training-jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Submit Training Job
         * @description Validate and persist one owner-scoped training request as a durable queue entry.
         */
        post: operations["submit_training_job_datasets__dataset_id__versions__version_id__training_jobs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/deletion-impact": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Dataset Deletion Impact
         * @description Return every dataset version, job, blocker, and stored byte affected by deletion.
         */
        get: operations["get_dataset_deletion_impact_datasets__dataset_id__deletion_impact_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Upload Dataset Version
         * @description Add a new immutable version to an owned dataset.
         */
        post: operations["upload_dataset_version_datasets__dataset_id__versions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/system/limits": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Dataset Limits
         * @description Expose effective non-secret dataset and storage limits for the authenticated owner.
         */
        get: operations["get_dataset_limits_system_limits_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/training-jobs/algorithms": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Training Algorithms
         * @description Expose the executable ML catalog so the UI never duplicates estimator rules.
         */
        get: operations["list_training_algorithms_training_jobs_algorithms_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/training-jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Training Jobs
         * @description List recent training runs owned by the authenticated user.
         */
        get: operations["list_training_jobs_training_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/training-jobs/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Compare Training Jobs
         * @description Compare two to four successful runs that share the same evaluation context.
         */
        post: operations["compare_training_jobs_training_jobs_compare_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/training-jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Training Job
         * @description Return one job only when it belongs to the authenticated owner.
         */
        get: operations["get_training_job_training_jobs__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/training-jobs/{job_id}/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Training Job Logs
         * @description Return a bounded sequence after the caller's last monotonic log cursor.
         */
        get: operations["get_training_job_logs_training_jobs__job_id__logs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/training-jobs/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Training Job
         * @description Cancel queued work immediately or request cancellation at a safe running boundary.
         */
        post: operations["cancel_training_job_training_jobs__job_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Models
         * @description List a bounded page of logical models owned by the authenticated user.
         */
        get: operations["list_models_models_get"];
        put?: never;
        /**
         * Create Model
         * @description Create a model and its first independently stored version from a successful run.
         */
        post: operations["create_model_models_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/{model_id}/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Model Versions
         * @description List a model's immutable version history, newest version first.
         */
        get: operations["list_model_versions_models__model_id__versions_get"];
        put?: never;
        /**
         * Create Model Version
         * @description Append the next immutable version to a model owned by the authenticated user.
         */
        post: operations["create_model_version_models__model_id__versions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/{model_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Model
         * @description Return a model summary only when its owner matches the authenticated user.
         */
        get: operations["get_model_models__model_id__get"];
        put?: never;
        post?: never;
        /** Delete Model */
        delete: operations["delete_model_models__model_id__delete"];
        options?: never;
        head?: never;
        /**
         * Patch Model
         * @description Update the model name or description; registered version snapshots stay immutable.
         */
        patch: operations["patch_model_models__model_id__patch"];
        trace?: never;
    };
    "/models/{model_id}/versions/{version_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Model Version
         * @description Inspect one immutable version without revealing another owner's registry data.
         */
        get: operations["get_model_version_models__model_id__versions__version_id__get"];
        put?: never;
        post?: never;
        /** Delete Model Version */
        delete: operations["delete_model_version_models__model_id__versions__version_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/{model_id}/versions/{version_id}/bundle": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Download Model Version Bundle
         * @description Download a verified, owner-scoped model bundle without exposing storage paths.
         */
        get: operations["download_model_version_bundle_models__model_id__versions__version_id__bundle_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Deployments
         * @description List a bounded page of deployments owned by the authenticated user.
         */
        get: operations["list_deployments_deployments_get"];
        put?: never;
        /**
         * Create Deployment
         * @description Create a deployment that remains inactive until its artifact passes preflight.
         */
        post: operations["create_deployment_deployments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments/{deployment_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Deployment
         * @description Return deployment metadata only when the authenticated owner matches.
         */
        get: operations["get_deployment_deployments__deployment_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments/{deployment_id}/activate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Activate Deployment
         * @description Activate only after a verified artifact passes a synthetic schema-derived self-check.
         */
        post: operations["activate_deployment_deployments__deployment_id__activate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments/{deployment_id}/deactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Deactivate Deployment
         * @description Mark a deployment inactive before evicting its model-version cache entry.
         */
        post: operations["deactivate_deployment_deployments__deployment_id__deactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments/{deployment_id}/api-keys": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Deployment Api Keys
         * @description List bounded, secret-free key history for an owned deployment.
         */
        get: operations["list_deployment_api_keys_deployments__deployment_id__api_keys_get"];
        put?: never;
        /**
         * Create Deployment Api Key
         * @description Create a key and disclose its plaintext exactly once in a non-cacheable response.
         */
        post: operations["create_deployment_api_key_deployments__deployment_id__api_keys_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments/{deployment_id}/api-keys/{api_key_id}/revoke": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revoke Deployment Api Key
         * @description Revoke a key immediately; repeating the operation is safe and idempotent.
         */
        post: operations["revoke_deployment_api_key_deployments__deployment_id__api_keys__api_key_id__revoke_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/deployments/{deployment_id}/api-keys/{api_key_id}/rotate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Rotate Deployment Api Key
         * @description Issue a successor and retain or revoke the previous key according to grace settings.
         */
        post: operations["rotate_deployment_api_key_deployments__deployment_id__api_keys__api_key_id__rotate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/deployments/{deployment_id}/predict": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Predict Deployment
         * @description Return one prediction using only the API key scoped to this deployment.
         */
        post: operations["predict_deployment_v1_deployments__deployment_id__predict_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/experiments/{job_id}/deletion-impact": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Experiment Deletion Impact */
        get: operations["get_experiment_deletion_impact_experiments__job_id__deletion_impact_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/experiments/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Experiment */
        delete: operations["delete_experiment_experiments__job_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/{model_id}/deletion-impact": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Model Deletion Impact */
        get: operations["get_model_deletion_impact_models__model_id__deletion_impact_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/models/{model_id}/versions/{version_id}/deletion-impact": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Model Version Deletion Impact */
        get: operations["get_model_version_deletion_impact_models__model_id__versions__version_id__deletion_impact_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * ClassScore
         * @description One finite estimator score associated with a classifier label.
         */
        ClassScore: {
            /** Label */
            label: string | number | boolean | null;
            /** Score */
            score: number;
        };
        /** CsrfResponse */
        CsrfResponse: {
            /** Csrf Token */
            csrf_token: string;
        };
        /** DatasetDeletionFileKindImpact */
        DatasetDeletionFileKindImpact: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "raw_upload" | "parquet_snapshot" | "model_artifact";
            /** File Count */
            file_count: number;
            /** Total Bytes */
            total_bytes: number;
        };
        /** DatasetDeletionImpactResponse */
        DatasetDeletionImpactResponse: {
            /** Dataset */
            dataset: {
                [key: string]: unknown;
            };
            /** Versions */
            versions: components["schemas"]["DatasetDeletionVersionImpact"][];
            /** Jobs */
            jobs: {
                [key: string]: number;
            };
            /** Training Jobs */
            training_jobs: {
                [key: string]: number;
            };
            /** Experiments */
            experiments: {
                [key: string]: unknown;
            }[];
            /** Models */
            models: {
                [key: string]: unknown;
            }[];
            /** Model Versions */
            model_versions: {
                [key: string]: unknown;
            }[];
            /** Deployments */
            deployments?: components["schemas"]["DeploymentDeletionImpact"][];
            /** Files By Kind */
            files_by_kind: components["schemas"]["DatasetDeletionFileKindImpact"][];
            /** Total File Count */
            total_file_count: number;
            /** Total Bytes */
            total_bytes: number;
            /** Blockers */
            blockers: {
                [key: string]: unknown;
            }[];
            /** Impact Token */
            impact_token: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /** DatasetDeletionResponse */
        DatasetDeletionResponse: {
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Status
             * @constant
             */
            status: "deletion_queued";
            /** Files Queued */
            files_queued: number;
            /** Total Bytes */
            total_bytes: number;
            /** Message */
            message: string;
        };
        /** DatasetDeletionVersionImpact */
        DatasetDeletionVersionImpact: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Version Number */
            version_number: number;
            /** Original Filename */
            original_filename: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "processing" | "ready" | "failed";
            /** Job Status */
            job_status: ("queued" | "running" | "succeeded" | "failed") | null;
            /** Row Count */
            row_count: number | null;
            /** Column Count */
            column_count: number | null;
            /** Raw Size Bytes */
            raw_size_bytes: number;
            /** Parquet Size Bytes */
            parquet_size_bytes: number | null;
        };
        /** DatasetDetailResponse */
        DatasetDetailResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Versions */
            versions: components["schemas"]["DatasetVersionResponse"][];
        };
        /** DatasetLimitsResponse */
        DatasetLimitsResponse: {
            /** Max Upload Bytes */
            max_upload_bytes: number;
            /** Max Dataset Rows */
            max_dataset_rows: number;
            /** Max Dataset Columns */
            max_dataset_columns: number;
            /** Max Queued Ingest Jobs */
            max_queued_ingest_jobs: number;
            /** Storage Quota Bytes */
            storage_quota_bytes: number;
            /** Storage Used Bytes */
            storage_used_bytes: number;
            /** Storage Remaining Bytes */
            storage_remaining_bytes: number;
        };
        /** DatasetListResponse */
        DatasetListResponse: {
            /** Items */
            items: components["schemas"]["DatasetSummaryResponse"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /** DatasetPreviewResponse */
        DatasetPreviewResponse: {
            /**
             * Version Id
             * Format: uuid
             */
            version_id: string;
            /** Columns */
            columns: string[];
            /** Rows */
            rows: {
                [key: string]: components["schemas"]["PreviewCell"];
            }[];
            /** Total Rows */
            total_rows: number;
            /** Returned Rows */
            returned_rows: number;
            /** Truncated */
            truncated: boolean;
            /** Columns Truncated */
            columns_truncated: boolean;
        };
        /** DatasetRenameRequest */
        DatasetRenameRequest: {
            /** Name */
            name: string;
        };
        /**
         * DatasetSummaryResponse
         * @description A dataset row shown in the user's library.
         */
        DatasetSummaryResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Version Count */
            version_count: number;
            /** Latest Version Number */
            latest_version_number: number | null;
        };
        /** DatasetUploadResponse */
        DatasetUploadResponse: {
            dataset: components["schemas"]["DatasetSummaryResponse"];
            version: components["schemas"]["DatasetVersionResponse"];
            /** Message */
            message: string;
        };
        /**
         * DatasetVersionResponse
         * @description Public version metadata; storage keys and filesystem paths remain private.
         */
        DatasetVersionResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Version Number */
            version_number: number;
            /** Original Filename */
            original_filename: string;
            /**
             * Source Format
             * @enum {string}
             */
            source_format: "csv" | "xlsx" | "xls";
            /** Raw Size Bytes */
            raw_size_bytes: number;
            /** Parquet Size Bytes */
            parquet_size_bytes: number | null;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "processing" | "ready" | "failed";
            /** Row Count */
            row_count: number | null;
            /** Column Count */
            column_count: number | null;
            /** Profile */
            profile?: {
                [key: string]: unknown;
            } | null;
            /** Error Code */
            error_code: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Completed At */
            completed_at: string | null;
        };
        /** DeletionFileKindImpact */
        DeletionFileKindImpact: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "raw_upload" | "parquet_snapshot" | "model_artifact";
            /** File Count */
            file_count: number;
            /** Total Bytes */
            total_bytes: number;
        };
        /**
         * DeploymentAPIKeyCreateRequest
         * @description Label metadata for a newly generated deployment key.
         */
        DeploymentAPIKeyCreateRequest: {
            /**
             * Label
             * @default Default key
             */
            label: string;
        };
        /**
         * DeploymentAPIKeyCreateResponse
         * @description The only response schema that carries a plaintext API key.
         */
        DeploymentAPIKeyCreateResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label */
            label: string;
            /** Prefix */
            prefix: string;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "grace" | "expired" | "revoked";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Expires At */
            expires_at: string | null;
            /** Revoked At */
            revoked_at: string | null;
            /** Rotated From Id */
            rotated_from_id: string | null;
            /** Key */
            key: string;
        };
        /** DeploymentAPIKeyListResponse */
        DeploymentAPIKeyListResponse: {
            /** Items */
            items: components["schemas"]["DeploymentAPIKeyResponse"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /**
         * DeploymentAPIKeyResponse
         * @description Safe key metadata; deliberately excludes the stored digest and plaintext token.
         */
        DeploymentAPIKeyResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label */
            label: string;
            /** Prefix */
            prefix: string;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "grace" | "expired" | "revoked";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Expires At */
            expires_at: string | null;
            /** Revoked At */
            revoked_at: string | null;
            /** Rotated From Id */
            rotated_from_id: string | null;
        };
        /**
         * DeploymentCreateRequest
         * @description Create an inactive deployment for one registered immutable model version.
         */
        DeploymentCreateRequest: {
            /**
             * Model Version Id
             * Format: uuid
             */
            model_version_id: string;
            /** Name */
            name: string;
        };
        /** DeploymentDeletionImpact */
        DeploymentDeletionImpact: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Status
             * @enum {string}
             */
            status: "inactive" | "active" | "failed";
            /**
             * Model Version Id
             * Format: uuid
             */
            model_version_id: string;
            /** Model Name */
            model_name: string;
            /** Version Number */
            version_number: number;
            /**
             * Will Be Deleted
             * @default true
             * @constant
             */
            will_be_deleted: true;
        };
        /** DeploymentListResponse */
        DeploymentListResponse: {
            /** Items */
            items: components["schemas"]["DeploymentResponse"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /**
         * DeploymentResponse
         * @description Public deployment metadata without artifact storage details or secrets.
         */
        DeploymentResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Model Id
             * Format: uuid
             */
            model_id: string;
            /** Model Name */
            model_name: string;
            /**
             * Model Version Id
             * Format: uuid
             */
            model_version_id: string;
            /** Model Version Number */
            model_version_number: number;
            /** Name */
            name: string;
            /**
             * Status
             * @enum {string}
             */
            status: "inactive" | "active" | "failed";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Activated At */
            activated_at: string | null;
            /** Deactivated At */
            deactivated_at: string | null;
        };
        /**
         * ExperimentComparisonContextResponse
         * @description The evaluation conditions that must be identical across compared runs.
         */
        ExperimentComparisonContextResponse: {
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /** Dataset Name */
            dataset_name: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Target Column */
            target_column: string;
            /** Train Percent */
            train_percent: number;
            /** Validation Percent */
            validation_percent: number;
            /** Test Percent */
            test_percent: number;
            /** Random Seed */
            random_seed: number;
            /** Stratify */
            stratify: boolean;
            /** Remove Duplicates */
            remove_duplicates: boolean;
            /** Drop Rows Columns */
            drop_rows_columns: string[];
        };
        /**
         * ExperimentComparisonPartitionResponse
         * @description Finite, bounded metrics for one persisted evaluation partition.
         */
        ExperimentComparisonPartitionResponse: {
            /** Rows */
            rows: number;
            /** Metrics */
            metrics: {
                [key: string]: number;
            };
        };
        /**
         * ExperimentComparisonRequest
         * @description A bounded selection of completed experiment runs owned by one user.
         */
        ExperimentComparisonRequest: {
            /** Job Ids */
            job_ids: string[];
        };
        /**
         * ExperimentComparisonResponse
         * @description Comparable completed runs with the test partition designated as primary.
         */
        ExperimentComparisonResponse: {
            /**
             * Primary Partition
             * @default test
             * @constant
             */
            primary_partition: "test";
            context: components["schemas"]["ExperimentComparisonContextResponse"];
            /** Runs */
            runs: components["schemas"]["ExperimentComparisonRunResponse"][];
        };
        /**
         * ExperimentComparisonRunResponse
         * @description Safe per-run configuration and evaluation data; storage keys stay private.
         */
        ExperimentComparisonRunResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Completed At
             * Format: date-time
             */
            completed_at: string;
            /** Algorithm Id */
            algorithm_id: string;
            /** Algorithm Parameters */
            algorithm_parameters: {
                [key: string]: string | number | boolean | null;
            };
            /**
             * Matrix Format
             * @enum {string}
             */
            matrix_format: "dense" | "sparse";
            /** Features */
            features: components["schemas"]["TrainingJobFeatureSetupResponse"][];
            /** Partitions */
            partitions: {
                [key: string]: components["schemas"]["ExperimentComparisonPartitionResponse"];
            };
        };
        /**
         * ExperimentFeatureConfigurationRequest
         * @description One selected input feature and its missing-value/encoding policy.
         */
        ExperimentFeatureConfigurationRequest: {
            /** Column */
            column: string;
            /**
             * Missing Strategy
             * @enum {string}
             */
            missing_strategy: "mean" | "median" | "most_frequent" | "constant" | "drop_rows";
            /**
             * Fill Value
             * @default 0
             */
            fill_value: string;
            /**
             * Encoding
             * @default one_hot
             * @enum {string}
             */
            encoding: "one_hot" | "ordinal";
            /** Ordinal Categories */
            ordinal_categories?: string[];
        };
        /**
         * ExperimentLeakageWarningResponse
         * @description One training-only leakage or data-quality warning.
         */
        ExperimentLeakageWarningResponse: {
            /** Code */
            code: string;
            /** Column */
            column: string;
            /** Message */
            message: string;
        };
        /**
         * ExperimentPreviewRequest
         * @description Unpersisted experiment draft sent to the preparation preview.
         */
        ExperimentPreviewRequest: {
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Target Column */
            target_column: string;
            /** Features */
            features: components["schemas"]["ExperimentFeatureConfigurationRequest"][];
            /**
             * Remove Duplicates
             * @default false
             */
            remove_duplicates: boolean;
            /**
             * Train Percent
             * @default 70
             */
            train_percent: number;
            /**
             * Validation Percent
             * @default 0
             */
            validation_percent: number;
            /**
             * Test Percent
             * @default 30
             */
            test_percent: number;
            /**
             * Random Seed
             * @default 42
             */
            random_seed: number;
            /**
             * Stratify
             * @default true
             */
            stratify: boolean;
            /**
             * Matrix Format
             * @default auto
             * @enum {string}
             */
            matrix_format: "auto" | "dense" | "sparse";
        };
        /**
         * ExperimentPreviewResponse
         * @description Bounded prepared-data preview and the effective resource estimates.
         */
        ExperimentPreviewResponse: {
            /** Dataset Rows */
            dataset_rows: number;
            /** Duplicate Rows Removed */
            duplicate_rows_removed: number;
            /** Target Rows Removed */
            target_rows_removed: number;
            /** Drop Rows Removed */
            drop_rows_removed: number;
            /** Usable Rows */
            usable_rows: number;
            /** Split Rows */
            split_rows: {
                [key: string]: number;
            };
            /**
             * Matrix Format
             * @enum {string}
             */
            matrix_format: "dense" | "sparse";
            /** Matrix Shape */
            matrix_shape: {
                [key: string]: number[] | null;
            };
            /** Generated Feature Count */
            generated_feature_count: number;
            /** Training Category Counts */
            training_category_counts: {
                [key: string]: number;
            };
            /** Unseen Categories */
            unseen_categories: components["schemas"]["ExperimentUnseenCategoryResponse"][];
            /** Memory Estimate */
            memory_estimate: {
                [key: string]: number;
            };
            /** Feature Names */
            feature_names: string[];
            /** Training Preview */
            training_preview: (string | number | boolean | null)[][];
            /** Leakage Warnings */
            leakage_warnings: components["schemas"]["ExperimentLeakageWarningResponse"][];
            /** Split */
            split: {
                [key: string]: unknown;
            };
            /** Training Only Fit */
            training_only_fit: boolean;
            /** Estimator Fitted */
            estimator_fitted: boolean;
        };
        /**
         * ExperimentUnseenCategoryResponse
         * @description A category seen in a held-out partition but absent from training.
         */
        ExperimentUnseenCategoryResponse: {
            /** Column */
            column: string;
            /**
             * Partition
             * @enum {string}
             */
            partition: "validation" | "test";
            /** Count */
            count: number;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * HealthResponse
         * @description Typed success payload shared by the liveness and readiness endpoints.
         */
        HealthResponse: {
            /**
             * Status
             * @enum {string}
             */
            status: "live" | "ready";
        };
        /** LoginRequest */
        LoginRequest: {
            /** Email */
            email: string;
            /** Password */
            password: string;
            /**
             * Remember Me
             * @default false
             */
            remember_me: boolean;
        };
        /** MessageResponse */
        MessageResponse: {
            /** Message */
            message: string;
        };
        /**
         * ModelCreateRequest
         * @description Create a logical model and register its first successful training run.
         */
        ModelCreateRequest: {
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /**
             * Source Training Job Id
             * Format: uuid
             */
            source_training_job_id: string;
        };
        /** ModelListResponse */
        ModelListResponse: {
            /** Items */
            items: components["schemas"]["ModelSummaryResponse"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /** ModelRegistrationResponse */
        ModelRegistrationResponse: {
            model: components["schemas"]["ModelSummaryResponse"];
            version: components["schemas"]["ModelVersionResponse"];
        };
        /**
         * ModelSummaryResponse
         * @description Owner-visible logical model metadata and version-count summary.
         */
        ModelSummaryResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string;
            /** Version Count */
            version_count: number;
            /** Latest Version Number */
            latest_version_number: number | null;
        };
        /**
         * ModelUpdateRequest
         * @description Change model-level display metadata without modifying registered versions.
         */
        ModelUpdateRequest: {
            /** Name */
            name?: string | null;
            /** Description */
            description?: string | null;
        };
        /**
         * ModelVersionCreateRequest
         * @description Register another successful training run as the next model version.
         */
        ModelVersionCreateRequest: {
            /**
             * Source Training Job Id
             * Format: uuid
             */
            source_training_job_id: string;
        };
        /** ModelVersionListResponse */
        ModelVersionListResponse: {
            /** Items */
            items: components["schemas"]["ModelVersionResponse"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /**
         * ModelVersionResponse
         * @description Immutable version metadata; private storage keys and filesystem paths are omitted.
         */
        ModelVersionResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Model Id
             * Format: uuid
             */
            model_id: string;
            /** Version Number */
            version_number: number;
            /**
             * Source Training Job Id
             * Format: uuid
             */
            source_training_job_id: string;
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /** Dataset Name */
            dataset_name: string;
            /** Dataset Version Number */
            dataset_version_number: number;
            /** Task Type */
            task_type: string;
            /** Algorithm Id */
            algorithm_id: string;
            /** Matrix Format */
            matrix_format: string;
            /** Algorithm Parameters */
            algorithm_parameters: {
                [key: string]: unknown;
            };
            /** Experiment Config */
            experiment_config: {
                [key: string]: unknown;
            };
            /** Evaluation Snapshot */
            evaluation_snapshot: {
                [key: string]: unknown;
            };
            /** Artifact Size Bytes */
            artifact_size_bytes: number;
            /** Artifact Sha256 */
            artifact_sha256: string;
            /** Manifest Size Bytes */
            manifest_size_bytes: number;
            /** Manifest Metadata */
            manifest_metadata: {
                [key: string]: unknown;
            };
            /** Created At */
            created_at: string;
        };
        /** PasswordChangeRequest */
        PasswordChangeRequest: {
            /** Current Password */
            current_password: string;
            /** New Password */
            new_password: string;
        };
        /**
         * PredictionResponse
         * @description One prediction from an active deployment, without internal artifact metadata.
         */
        PredictionResponse: {
            /**
             * Deployment Id
             * Format: uuid
             */
            deployment_id: string;
            /**
             * Model Version Id
             * Format: uuid
             */
            model_version_id: string;
            /** Prediction */
            prediction: string | number | boolean | null;
            /** Score Type */
            score_type?: ("probability" | "decision") | null;
            /** Scores */
            scores?: components["schemas"]["ClassScore"][] | null;
        };
        PreviewCell: string | number | boolean | null;
        /** ProfileUpdateRequest */
        ProfileUpdateRequest: {
            /** Display Name */
            display_name: string;
        };
        /** RegistrationRequest */
        RegistrationRequest: {
            /** Email */
            email: string;
            /** Display Name */
            display_name: string;
            /** Password */
            password: string;
        };
        /** ResourceDeletionImpactResponse */
        ResourceDeletionImpactResponse: {
            /**
             * Resource Type
             * @enum {string}
             */
            resource_type: "experiment" | "model" | "model_version";
            /** Resource */
            resource: {
                [key: string]: unknown;
            };
            /** Dataset */
            dataset?: {
                [key: string]: unknown;
            } | null;
            /** Experiments */
            experiments: {
                [key: string]: unknown;
            }[];
            /** Models */
            models: {
                [key: string]: unknown;
            }[];
            /** Model Versions */
            model_versions: {
                [key: string]: unknown;
            }[];
            /** Deployments */
            deployments?: components["schemas"]["DeploymentDeletionImpact"][];
            /** Files By Kind */
            files_by_kind: components["schemas"]["DeletionFileKindImpact"][];
            /** Total File Count */
            total_file_count: number;
            /** Total Bytes */
            total_bytes: number;
            /** Blockers */
            blockers: {
                [key: string]: unknown;
            }[];
            /** Impact Token */
            impact_token: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /** ResourceDeletionResponse */
        ResourceDeletionResponse: {
            /**
             * Resource Id
             * Format: uuid
             */
            resource_id: string;
            /**
             * Resource Type
             * @enum {string}
             */
            resource_type: "experiment" | "model" | "model_version";
            /**
             * Status
             * @constant
             */
            status: "deletion_queued";
            /** Files Queued */
            files_queued: number;
            /** Total Bytes */
            total_bytes: number;
            /** Message */
            message: string;
        };
        /** SessionRevocationResponse */
        SessionRevocationResponse: {
            /** Message */
            message: string;
            /** Sessions Revoked */
            sessions_revoked: number;
        };
        /** TrainingAlgorithmCatalogResponse */
        TrainingAlgorithmCatalogResponse: {
            /** Items */
            items: components["schemas"]["TrainingAlgorithmResponse"][];
        };
        /**
         * TrainingAlgorithmParameterResponse
         * @description One catalog-owned option that can safely be presented by the browser.
         */
        TrainingAlgorithmParameterResponse: {
            /** Name */
            name: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "integer" | "number" | "boolean" | "choice";
            /** Default */
            default: string | number | boolean | null;
            /** Description */
            description: string;
            /** Choices */
            choices: (string | number | boolean | null)[];
            /** Minimum */
            minimum: number | null;
            /** Maximum */
            maximum: number | null;
            /** Nullable */
            nullable: boolean;
        };
        /**
         * TrainingAlgorithmResponse
         * @description Public estimator metadata; estimator implementation details stay private.
         */
        TrainingAlgorithmResponse: {
            /** Id */
            id: string;
            /** Display Name */
            display_name: string;
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Available */
            available: boolean;
            /** Unavailable Reason */
            unavailable_reason: string | null;
            /** Parameters */
            parameters: components["schemas"]["TrainingAlgorithmParameterResponse"][];
            /** Sparse Supported */
            sparse_supported: boolean;
            /** Sparse Restrictions */
            sparse_restrictions: components["schemas"]["TrainingAlgorithmSparseRestrictionResponse"][];
        };
        /**
         * TrainingAlgorithmSparseRestrictionResponse
         * @description A catalog-owned parameter restriction for sparse matrices.
         */
        TrainingAlgorithmSparseRestrictionResponse: {
            /** Parameter */
            parameter: string;
            /** Disallowed Values */
            disallowed_values: (string | number | boolean | null)[];
            /** Message */
            message: string;
        };
        /**
         * TrainingJobDetailResponse
         * @description Owner-visible training state; filesystem keys stay private.
         */
        TrainingJobDetailResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
            /**
             * Stage
             * @enum {string}
             */
            stage: "queued" | "loading" | "preparing" | "fitting" | "evaluating" | "saving" | "completed" | "failed" | "cancelled";
            /** Algorithm Id */
            algorithm_id: string;
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /**
             * Matrix Format
             * @enum {string}
             */
            matrix_format: "dense" | "sparse";
            /** Attempt Count */
            attempt_count: number;
            /** Memory Estimate Bytes */
            memory_estimate_bytes: number;
            /** Memory Budget Bytes */
            memory_budget_bytes: number;
            /** Train Rows */
            train_rows: number;
            /** Generated Feature Count */
            generated_feature_count: number;
            /** Cancel Requested */
            cancel_requested: boolean;
            /** Error Code */
            error_code: string | null;
            /** Result */
            result: {
                [key: string]: unknown;
            } | null;
            experiment_setup: components["schemas"]["TrainingJobExperimentSetupResponse"] | null;
            /** Artifact Available */
            artifact_available: boolean;
            /** Artifact Size Bytes */
            artifact_size_bytes: number | null;
            /** Elapsed Seconds */
            elapsed_seconds: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Started At */
            started_at: string | null;
            /** Heartbeat At */
            heartbeat_at: string | null;
            /** Completed At */
            completed_at: string | null;
        };
        /**
         * TrainingJobExperimentSetupResponse
         * @description Safe, owner-visible snapshot used to reopen the experiment wizard.
         */
        TrainingJobExperimentSetupResponse: {
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /** Dataset Name */
            dataset_name: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Target Column */
            target_column: string;
            /** Features */
            features: components["schemas"]["TrainingJobFeatureSetupResponse"][];
            /** Remove Duplicates */
            remove_duplicates: boolean;
            /** Train Percent */
            train_percent: number;
            /** Validation Percent */
            validation_percent: number;
            /** Test Percent */
            test_percent: number;
            /** Random Seed */
            random_seed: number;
            /** Stratify */
            stratify: boolean;
            /**
             * Matrix Format
             * @enum {string}
             */
            matrix_format: "auto" | "dense" | "sparse";
            /** Algorithm Id */
            algorithm_id: string;
            /** Algorithm Parameters */
            algorithm_parameters: {
                [key: string]: string | number | boolean | null;
            };
        };
        /**
         * TrainingJobFeatureSetupResponse
         * @description One selected feature's persisted preprocessing settings.
         */
        TrainingJobFeatureSetupResponse: {
            /** Column */
            column: string;
            /**
             * Missing Strategy
             * @enum {string}
             */
            missing_strategy: "mean" | "median" | "most_frequent" | "constant" | "drop_rows";
            /** Fill Value */
            fill_value: string;
            /**
             * Encoding
             * @enum {string}
             */
            encoding: "one_hot" | "ordinal";
            /** Ordinal Categories */
            ordinal_categories: string[];
        };
        /**
         * TrainingJobListItem
         * @description Small owner-visible receipt for a saved training run.
         */
        TrainingJobListItem: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Algorithm Id */
            algorithm_id: string;
            /**
             * Matrix Format
             * @enum {string}
             */
            matrix_format: "dense" | "sparse";
            /** Artifact Available */
            artifact_available: boolean;
            /** Artifact Size Bytes */
            artifact_size_bytes: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Started At */
            started_at: string | null;
            /** Completed At */
            completed_at: string | null;
        };
        /** TrainingJobListResponse */
        TrainingJobListResponse: {
            /** Items */
            items: components["schemas"]["TrainingJobListItem"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /** TrainingJobLogItem */
        TrainingJobLogItem: {
            /** Id */
            id: number;
            /**
             * Stage
             * @enum {string}
             */
            stage: "queued" | "loading" | "preparing" | "fitting" | "evaluating" | "saving" | "completed" | "failed" | "cancelled";
            /** Message */
            message: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** TrainingJobLogsResponse */
        TrainingJobLogsResponse: {
            /** Items */
            items: components["schemas"]["TrainingJobLogItem"][];
            /** Next Cursor */
            next_cursor: number;
        };
        /**
         * TrainingJobResponse
         * @description Public durable training-job receipt; private config and storage keys stay hidden.
         */
        TrainingJobResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Algorithm Id */
            algorithm_id: string;
            /**
             * Matrix Format
             * @enum {string}
             */
            matrix_format: "dense" | "sparse";
            /** Memory Estimate Bytes */
            memory_estimate_bytes: number;
            /** Memory Budget Bytes */
            memory_budget_bytes: number;
            /** Train Rows */
            train_rows: number;
            /** Generated Feature Count */
            generated_feature_count: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * TrainingJobSubmissionRequest
         * @description Reviewed preparation settings plus one catalog-owned estimator selection.
         */
        TrainingJobSubmissionRequest: {
            /**
             * Task Type
             * @enum {string}
             */
            task_type: "classification" | "regression";
            /** Target Column */
            target_column: string;
            /** Features */
            features: components["schemas"]["ExperimentFeatureConfigurationRequest"][];
            /**
             * Remove Duplicates
             * @default false
             */
            remove_duplicates: boolean;
            /**
             * Train Percent
             * @default 70
             */
            train_percent: number;
            /**
             * Validation Percent
             * @default 0
             */
            validation_percent: number;
            /**
             * Test Percent
             * @default 30
             */
            test_percent: number;
            /**
             * Random Seed
             * @default 42
             */
            random_seed: number;
            /**
             * Stratify
             * @default true
             */
            stratify: boolean;
            /**
             * Matrix Format
             * @default auto
             * @enum {string}
             */
            matrix_format: "auto" | "dense" | "sparse";
            /** Algorithm Id */
            algorithm_id: string;
            /** Algorithm Parameters */
            algorithm_parameters?: {
                [key: string]: unknown;
            };
        };
        /**
         * UserResponse
         * @description Public account fields; password hashes and session tokens are never serialized.
         */
        UserResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Email */
            email: string;
            /** Display Name */
            display_name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_live_health_live_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
    health_ready_health_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
    csrf_bootstrap_auth_csrf_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CsrfResponse"];
                };
            };
        };
    };
    register_auth_register_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RegistrationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    login_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    current_user_auth_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
        };
    };
    logout_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageResponse"];
                };
            };
        };
    };
    logout_all_auth_logout_all_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionRevocationResponse"];
                };
            };
        };
    };
    update_profile_auth_profile_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProfileUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    change_password_auth_password_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordChangeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_datasets_datasets_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_dataset_datasets_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetUploadResponse"];
                };
            };
        };
    };
    get_dataset_datasets__dataset_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_dataset_datasets__dataset_id__delete: {
        parameters: {
            query: {
                impact_token: string;
                cascade?: boolean;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetDeletionResponse"];
                };
            };
            /** @description The impact is stale or active ingestion/training jobs block deletion. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rename_dataset_datasets__dataset_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DatasetRenameRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_dataset_version_datasets__dataset_id__versions__version_id__preview_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path: {
                dataset_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetPreviewResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_dataset_experiment_datasets__dataset_id__versions__version_id__experiment_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExperimentPreviewRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExperimentPreviewResponse"];
                };
            };
            /** @description The selected dataset version is not ready. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description The experiment draft violates preprocessing or resource limits. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    submit_training_job_datasets__dataset_id__versions__version_id__training_jobs_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrainingJobSubmissionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingJobResponse"];
                };
            };
            /** @description The selected dataset version is not ready. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description The experiment, estimator, or resource estimate is invalid. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description The per-user or global training queue is full. */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_dataset_deletion_impact_datasets__dataset_id__deletion_impact_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetDeletionImpactResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_dataset_version_datasets__dataset_id__versions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetUploadResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_dataset_limits_system_limits_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetLimitsResponse"];
                };
            };
        };
    };
    list_training_algorithms_training_jobs_algorithms_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingAlgorithmCatalogResponse"];
                };
            };
        };
    };
    list_training_jobs_training_jobs_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingJobListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    compare_training_jobs_training_jobs_compare_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExperimentComparisonRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExperimentComparisonResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_training_job_training_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingJobDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_training_job_logs_training_jobs__job_id__logs_get: {
        parameters: {
            query?: {
                after?: number;
                limit?: number;
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingJobLogsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_training_job_training_jobs__job_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingJobDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_models_models_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_model_models_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelRegistrationResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_model_versions_models__model_id__versions_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelVersionListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_model_version_models__model_id__versions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelVersionCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelRegistrationResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_model_models__model_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelSummaryResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_model_models__model_id__delete: {
        parameters: {
            query: {
                impact_token: string;
                cascade?: boolean;
            };
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResourceDeletionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_model_models__model_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelSummaryResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_model_version_models__model_id__versions__version_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelVersionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_model_version_models__model_id__versions__version_id__delete: {
        parameters: {
            query: {
                impact_token: string;
                cascade?: boolean;
            };
            header?: never;
            path: {
                model_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResourceDeletionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_model_version_bundle_models__model_id__versions__version_id__bundle_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/zip": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_deployments_deployments_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_deployment_deployments_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeploymentCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_deployment_deployments__deployment_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    activate_deployment_deployments__deployment_id__activate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deactivate_deployment_deployments__deployment_id__deactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_deployment_api_keys_deployments__deployment_id__api_keys_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentAPIKeyListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_deployment_api_key_deployments__deployment_id__api_keys_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeploymentAPIKeyCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentAPIKeyCreateResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_deployment_api_key_deployments__deployment_id__api_keys__api_key_id__revoke_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
                api_key_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentAPIKeyResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rotate_deployment_api_key_deployments__deployment_id__api_keys__api_key_id__rotate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
                api_key_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeploymentAPIKeyCreateResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    predict_deployment_v1_deployments__deployment_id__predict_post: {
        parameters: {
            query?: never;
            header?: {
                authorization?: string | null;
            };
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PredictionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_experiment_deletion_impact_experiments__job_id__deletion_impact_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResourceDeletionImpactResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_experiment_experiments__job_id__delete: {
        parameters: {
            query: {
                impact_token: string;
                cascade?: boolean;
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResourceDeletionResponse"];
                };
            };
            /** @description The impact is stale or active training blocks deletion. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_model_deletion_impact_models__model_id__deletion_impact_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResourceDeletionImpactResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_model_version_deletion_impact_models__model_id__versions__version_id__deletion_impact_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
                version_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResourceDeletionImpactResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
