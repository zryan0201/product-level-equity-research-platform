import 'dashboard_payload.dart';

class MobileAgentAppState {
  MobileAgentAppState({
    required this.generatedAt,
    required this.appStateVersion,
    required this.appKind,
    required this.agentMode,
    required this.supportedClients,
    required this.searchPromptPlaceholder,
    required this.capabilitySummary,
    required this.featuredCompany,
    required this.recentJobs,
    required this.activeJob,
  });

  final String generatedAt;
  final String appStateVersion;
  final String appKind;
  final String agentMode;
  final List<String> supportedClients;
  final String searchPromptPlaceholder;
  final AgentCapabilitySummary capabilitySummary;
  final FeaturedCompanyWorkspace featuredCompany;
  final List<AgentJobRecord> recentJobs;
  final AgentJobRecord activeJob;

  DashboardPayload get activePayload => featuredCompany.appPayload;

  factory MobileAgentAppState.fromJson(Map<String, dynamic> json) {
    return MobileAgentAppState(
      generatedAt: json.string('generated_at'),
      appStateVersion: json.string('app_state_version'),
      appKind: json.string('app_kind'),
      agentMode: json.string('agent_mode'),
      supportedClients: json.stringList('supported_clients'),
      searchPromptPlaceholder: json.string('search_prompt_placeholder'),
      capabilitySummary: AgentCapabilitySummary.fromJson(
        json.object('capability_summary'),
      ),
      featuredCompany: FeaturedCompanyWorkspace.fromJson(
        json.object('featured_company'),
      ),
      recentJobs: json
          .list('recent_jobs')
          .map(AgentJobRecord.fromJson)
          .toList(),
      activeJob: AgentJobRecord.fromJson(json.object('active_job')),
    );
  }
}

class AgentCapabilitySummary {
  AgentCapabilitySummary({
    required this.mobileRole,
    required this.backendRole,
    required this.agentRole,
  });

  final String mobileRole;
  final String backendRole;
  final String agentRole;

  factory AgentCapabilitySummary.fromJson(Map<String, dynamic> json) {
    return AgentCapabilitySummary(
      mobileRole: json.string('mobile_role'),
      backendRole: json.string('backend_role'),
      agentRole: json.string('agent_role'),
    );
  }
}

class FeaturedCompanyWorkspace {
  FeaturedCompanyWorkspace({
    required this.companyId,
    required this.name,
    required this.ticker,
    required this.profileLabel,
    required this.supportLevel,
    required this.summary,
    required this.activePayloadPath,
    required this.appPayload,
  });

  final String companyId;
  final String name;
  final String ticker;
  final String profileLabel;
  final String supportLevel;
  final String summary;
  final String activePayloadPath;
  final DashboardPayload appPayload;

  factory FeaturedCompanyWorkspace.fromJson(Map<String, dynamic> json) {
    return FeaturedCompanyWorkspace(
      companyId: json.string('company_id'),
      name: json.string('name'),
      ticker: json.string('ticker'),
      profileLabel: json.string('profile_label'),
      supportLevel: json.string('support_level'),
      summary: json.string('summary'),
      activePayloadPath: json.string('active_payload_path'),
      appPayload: DashboardPayload.fromJson(json.object('app_payload')),
    );
  }
}

class AgentJobRecord {
  AgentJobRecord({
    required this.jobId,
    required this.companyQuery,
    required this.companyId,
    required this.companyName,
    required this.ticker,
    required this.status,
    required this.workflowStage,
    required this.requestedAt,
    required this.completedAt,
    required this.supportLevel,
    required this.internalProfile,
    required this.summaryHeadline,
    required this.summaryNote,
    required this.eligiblePeerCount,
    required this.comparisonCount,
    required this.candidateReviewCount,
    required this.needsReviewCount,
  });

  final String jobId;
  final String companyQuery;
  final String companyId;
  final String companyName;
  final String ticker;
  final String status;
  final String workflowStage;
  final String requestedAt;
  final String? completedAt;
  final String supportLevel;
  final String internalProfile;
  final String summaryHeadline;
  final String summaryNote;
  final int eligiblePeerCount;
  final int comparisonCount;
  final int candidateReviewCount;
  final int needsReviewCount;

  String get displayName => companyName.isNotEmpty ? companyName : companyQuery;

  bool get isCompleted =>
      status == 'completed' || status == 'completed_anchor_only';

  factory AgentJobRecord.fromJson(Map<String, dynamic> json) {
    return AgentJobRecord(
      jobId: json.string('job_id'),
      companyQuery: json.string('company_query'),
      companyId: json.string('company_id'),
      companyName: json.string('company_name'),
      ticker: json.string('ticker'),
      status: json.string('status'),
      workflowStage: json.string('workflow_stage'),
      requestedAt: json.string('requested_at'),
      completedAt: json['completed_at'] == null
          ? null
          : json.string('completed_at'),
      supportLevel: json.string('support_level'),
      internalProfile: json.string('internal_profile'),
      summaryHeadline: json.string('summary_headline'),
      summaryNote: json.string('summary_note'),
      eligiblePeerCount: json.intValue('eligible_peer_count'),
      comparisonCount: json.intValue('comparison_count'),
      candidateReviewCount: json.intValue('candidate_review_count'),
      needsReviewCount: json.intValue('needs_review_count'),
    );
  }

  factory AgentJobRecord.queued(String query) {
    final normalized = query.trim();
    final slug = normalized
        .toLowerCase()
        .replaceAll(RegExp(r'[^a-z0-9]+'), '_')
        .replaceAll(RegExp(r'^_+|_+$'), '');
    final now = DateTime.now().toUtc().toIso8601String();
    return AgentJobRecord(
      jobId: 'job_${slug.isEmpty ? 'company' : slug}_queued',
      companyQuery: normalized,
      companyId: slug,
      companyName: normalized,
      ticker: '',
      status: 'queued',
      workflowStage: 'pending_agent_run',
      requestedAt: now,
      completedAt: null,
      supportLevel: 'pending',
      internalProfile: 'Pending routing',
      summaryHeadline: 'Agent run queued for $normalized.',
      summaryNote:
          'This mobile client is ready to hand the request to a backend agent job once the API layer is connected.',
      eligiblePeerCount: 0,
      comparisonCount: 0,
      candidateReviewCount: 0,
      needsReviewCount: 0,
    );
  }
}
