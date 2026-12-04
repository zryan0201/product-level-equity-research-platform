import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';

class ReviewQueueScreen extends StatelessWidget {
  const ReviewQueueScreen({super.key, required this.payload});

  final DashboardPayload payload;

  @override
  Widget build(BuildContext context) {
    final reviewQueue = payload.reviewQueue;
    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 12, 24, 28),
      children: <Widget>[
        PageIntro(
          eyebrow: 'Review Queue',
          title: 'Human review stays in the workflow',
          subtitle:
              'This page makes the confidence-gating strategy visible: lower-confidence comparisons stay reviewable instead of pretending to be final truth.',
          trailing: Wrap(
            spacing: 10,
            runSpacing: 10,
            children: <Widget>[
              PillTag(
                label: '${reviewQueue.candidateForReviewCount} candidate',
                color: AppTheme.amber,
              ),
              PillTag(
                label: '${reviewQueue.needsReviewCount} needs review',
                color: AppTheme.terracotta,
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Review gating summary',
          subtitle:
              'A simple view of how much of the current output is ready for analyst inspection.',
          child: Wrap(
            spacing: 14,
            runSpacing: 14,
            children: <Widget>[
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Candidate for review',
                  value: '${reviewQueue.candidateForReviewCount}',
                  detail: 'Closer to usable, but still analyst-checked.',
                  accent: AppTheme.amber,
                ),
              ),
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Needs review',
                  value: '${reviewQueue.needsReviewCount}',
                  detail: 'Lower-confidence or broader edge cases.',
                  accent: AppTheme.terracotta,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        _ReviewSection(
          title: 'Candidate for review',
          subtitle:
              'These are the first records an analyst would likely check.',
          items: reviewQueue.candidateForReview,
          payload: payload,
        ),
        const SizedBox(height: 18),
        _ReviewSection(
          title: 'Needs review',
          subtitle:
              'These records are still useful, but the app is intentionally conservative before presenting them as strong matches.',
          items: reviewQueue.needsReview,
          payload: payload,
        ),
      ],
    );
  }
}

class _ReviewSection extends StatelessWidget {
  const _ReviewSection({
    required this.title,
    required this.subtitle,
    required this.items,
    required this.payload,
  });

  final String title;
  final String subtitle;
  final List<ReviewComparisonItem> items;
  final DashboardPayload payload;

  @override
  Widget build(BuildContext context) {
    return DashboardSectionCard(
      title: title,
      subtitle: subtitle,
      child: items.isEmpty
          ? const EmptyStateCard(
              message: 'Nothing is waiting here yet.',
              hint:
                  'As more comparisons are generated, they will surface here automatically.',
            )
          : Column(
              children: items.map((ReviewComparisonItem item) {
                return Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: ComparisonInsightCard(
                    title:
                        '${item.anchorProductName} → ${payload.peerCompanyName(item.peerCompanyId)} / ${payload.peerProductName(item.peerCompanyId, item.peerProductId)}',
                    subtitle:
                        '${item.matchType.replaceAll('_', ' ')} comparison staged for review.',
                    status: item.status,
                    matchType: item.matchType,
                    confidenceLabel: item.confidenceLabel,
                    confidenceScore: item.confidenceScore,
                    relevanceScore: item.overallRelevanceScore,
                    rationale: item.rationale,
                    analystNote: item.analystNote,
                    evidence: item.evidence,
                  ),
                );
              }).toList(),
            ),
    );
  }
}
