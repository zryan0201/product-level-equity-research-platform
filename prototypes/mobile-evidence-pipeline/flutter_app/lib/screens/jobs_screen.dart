import 'package:flutter/material.dart';

import '../models/mobile_agent_app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';

class JobsScreen extends StatelessWidget {
  const JobsScreen({
    super.key,
    required this.state,
    required this.recentJobs,
    required this.onOpenWorkspace,
  });

  final MobileAgentAppState state;
  final List<AgentJobRecord> recentJobs;
  final VoidCallback onOpenWorkspace;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(8, 4, 8, 28),
      children: <Widget>[
        PageIntro(
          eyebrow: 'Jobs',
          title: 'Agent job queue',
          subtitle:
              'This screen is where a mobile app can feel truly agentic: users launch a job, monitor progress, then jump into the finished workspace.',
          trailing: Wrap(
            spacing: 8,
            runSpacing: 8,
            children: <Widget>[
              PillTag(
                label: '${recentJobs.length} recent jobs',
                color: AppTheme.seafoam,
              ),
              StatusBadge(label: state.activeJob.status),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Active job summary',
          subtitle:
              'The current featured company is fully comparison-ready, which makes it the best demo path right now.',
          trailing: FilledButton(
            onPressed: onOpenWorkspace,
            child: const Text('Open workspace'),
          ),
          child: Wrap(
            spacing: 14,
            runSpacing: 14,
            children: <Widget>[
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Eligible peers',
                  value: '${state.activeJob.eligiblePeerCount}',
                  detail: 'Current public comparables retained.',
                ),
              ),
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Comparisons',
                  value: '${state.activeJob.comparisonCount}',
                  detail: 'Structured product-level matches.',
                  accent: AppTheme.seafoam,
                ),
              ),
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Candidate review',
                  value: '${state.activeJob.candidateReviewCount}',
                  detail: 'Closer to analyst-ready.',
                  accent: AppTheme.amber,
                ),
              ),
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Needs review',
                  value: '${state.activeJob.needsReviewCount}',
                  detail: 'Held back by confidence gating.',
                  accent: AppTheme.terracotta,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Recent jobs',
          subtitle:
              'These are the jobs a user would see across sessions as they research multiple companies from a phone.',
          child: Column(
            children: recentJobs.map((AgentJobRecord job) {
              return Padding(
                padding: const EdgeInsets.only(bottom: 14),
                child: Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(color: AppTheme.border),
                    color: Colors.white,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Wrap(
                        spacing: 12,
                        runSpacing: 10,
                        alignment: WrapAlignment.spaceBetween,
                        children: <Widget>[
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Text(
                                job.displayName,
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                              const SizedBox(height: 6),
                              Text(
                                job.summaryHeadline,
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ],
                          ),
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: <Widget>[
                              StatusBadge(label: job.status),
                              PillTag(
                                label: job.workflowStage.replaceAll('_', ' '),
                                color: AppTheme.seafoam,
                              ),
                            ],
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Text(
                        job.summaryNote,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 12),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: <Widget>[
                          if (job.ticker.isNotEmpty)
                            PillTag(label: job.ticker, color: AppTheme.amber),
                          PillTag(
                            label: job.internalProfile,
                            color: AppTheme.parchment,
                          ),
                          PillTag(
                            label: '${job.comparisonCount} comparisons',
                            color: AppTheme.seafoam,
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Planned backend flow',
          subtitle:
              'This is the exact handoff pattern that will let the phone app stay lightweight while the backend does the hard work.',
          child: BulletList(
            items: <String>[
              'Mobile client posts a company query and receives a job id immediately.',
              'Backend agent decides official sources, runs extraction, and writes structured outputs.',
              'The app polls or subscribes for status updates until the workspace is ready.',
              'Low-confidence comparisons stay in review instead of being treated as final answers.',
            ],
          ),
        ),
      ],
    );
  }
}
