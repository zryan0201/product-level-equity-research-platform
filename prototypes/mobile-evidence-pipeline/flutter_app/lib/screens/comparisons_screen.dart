import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';

class ComparisonsScreen extends StatelessWidget {
  const ComparisonsScreen({super.key, required this.payload});

  final DashboardPayload payload;

  @override
  Widget build(BuildContext context) {
    final comparisonHub = payload.comparisonHub;
    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 12, 24, 28),
      children: <Widget>[
        PageIntro(
          eyebrow: 'Comparison Hub',
          title: 'Product-level matches with evidence',
          subtitle:
              'This is the core analytic layer: every comparison keeps scores, rationale, and source-backed evidence instead of only a yes-or-no label.',
          trailing: Wrap(
            spacing: 10,
            runSpacing: 10,
            children: <Widget>[
              PillTag(
                label: '${comparisonHub.comparisonCount} total comparisons',
                color: AppTheme.seafoam,
              ),
              PillTag(
                label: '${comparisonHub.topComparisons.length} spotlight cards',
                color: AppTheme.amber,
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Comparison summary',
          subtitle: 'A high-level read of the current matching pipeline.',
          child: Wrap(
            spacing: 14,
            runSpacing: 14,
            children: <Widget>[
              SizedBox(
                width: 220,
                child: MetricCard(
                  label: 'Total comparisons',
                  value: '${comparisonHub.comparisonCount}',
                  detail: 'Current records in the comparison hub.',
                ),
              ),
              ..._mapToMetricCards(
                labelPrefix: 'Status',
                items: comparisonHub.statusCounts,
                accent: AppTheme.seafoam,
              ),
              ..._mapToMetricCards(
                labelPrefix: 'Confidence',
                items: comparisonHub.confidenceCounts,
                accent: AppTheme.amber,
              ),
              ..._mapToMetricCards(
                labelPrefix: 'Match type',
                items: comparisonHub.matchTypeCounts,
                accent: AppTheme.terracotta,
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Top comparison cards',
          subtitle:
              'These are the strongest match records to demo first because they already carry explanation and evidence.',
          child: Column(
            children: comparisonHub.topComparisons.map((ComparisonCard card) {
              return Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: ComparisonInsightCard(
                  title:
                      '${payload.anchorProductName(card.anchorProductId)} → ${payload.peerCompanyName(card.peerCompanyId)} / ${payload.peerProductName(card.peerCompanyId, card.peerProductId)}',
                  subtitle:
                      '${payload.anchorProductById(card.anchorProductId)?.segmentName ?? 'Anchor product'} compared against a peer product candidate.',
                  status: card.status,
                  matchType: card.matchType,
                  confidenceLabel: card.confidenceLabel,
                  confidenceScore: card.confidenceScore,
                  relevanceScore: card.overallRelevanceScore,
                  rationale: card.rationale,
                  analystNote: card.analystNote,
                  evidence: card.evidence,
                ),
              );
            }).toList(),
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Matches by anchor product',
          subtitle:
              'This view helps the team see which anchor products already have broad peer coverage and which ones still need catalog work.',
          child: Wrap(
            spacing: 16,
            runSpacing: 16,
            children: comparisonHub.byAnchorProduct.map((
              AnchorComparisonGroup group,
            ) {
              return SizedBox(
                width: 360,
                child: Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    color: AppTheme.parchment,
                    borderRadius: BorderRadius.circular(22),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        group.anchorProductName,
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        group.segmentName,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 12),
                      PillTag(
                        label: '${group.matchCount} matches',
                        color: AppTheme.seafoam,
                      ),
                      const SizedBox(height: 14),
                      for (final ComparisonCard card in group.topMatches.take(
                        3,
                      )) ...<Widget>[
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(14),
                          margin: const EdgeInsets.only(bottom: 10),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(18),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Text(
                                '${payload.peerCompanyName(card.peerCompanyId)} / ${payload.peerProductName(card.peerCompanyId, card.peerProductId)}',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              const SizedBox(height: 8),
                              Wrap(
                                spacing: 8,
                                runSpacing: 8,
                                children: <Widget>[
                                  StatusBadge(label: card.status),
                                  ConfidenceBadge(
                                    label: card.confidenceLabel,
                                    score: card.confidenceScore,
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ),
      ],
    );
  }
}

List<Widget> _mapToMetricCards({
  required String labelPrefix,
  required Map<String, int> items,
  required Color accent,
}) {
  return items.entries.map((MapEntry<String, int> entry) {
    return SizedBox(
      width: 200,
      child: MetricCard(
        label: '$labelPrefix ${entry.key.replaceAll('_', ' ')}',
        value: '${entry.value}',
        accent: accent,
      ),
    );
  }).toList();
}
