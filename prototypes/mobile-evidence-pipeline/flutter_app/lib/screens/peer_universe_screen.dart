import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';

class PeerUniverseScreen extends StatelessWidget {
  const PeerUniverseScreen({super.key, required this.payload});

  final DashboardPayload payload;

  @override
  Widget build(BuildContext context) {
    final peerUniverse = payload.peerUniverse;
    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 12, 24, 28),
      children: <Widget>[
        PageIntro(
          eyebrow: 'Comparable Universe',
          title: 'Current public-company peer set',
          subtitle:
              'This view makes the comparable-company guardrail visible: peers must still be independent public companies before they enter the comparison engine.',
          trailing: Wrap(
            spacing: 10,
            runSpacing: 10,
            children: <Widget>[
              StatusBadge(
                label: peerUniverse.verificationEnabled
                    ? 'verification_enabled'
                    : 'manual_mode',
              ),
              PillTag(
                label: '${peerUniverse.eligibleCompanyCount} eligible',
                color: AppTheme.seafoam,
              ),
              PillTag(
                label: '${peerUniverse.excludedCompanyCount} excluded',
                color: AppTheme.terracotta,
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Universe controls',
          subtitle:
              'The rule below is what keeps the comparison set aligned with your project standard.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text(
                peerUniverse.comparableUniverseRule,
                style: Theme.of(context).textTheme.bodyLarge,
              ),
              const SizedBox(height: 18),
              Wrap(
                spacing: 14,
                runSpacing: 14,
                children: <Widget>[
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Eligible peers',
                      value: '${peerUniverse.eligibleCompanyCount}',
                      detail: 'Passed the public-company gate.',
                      accent: AppTheme.seafoam,
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Excluded peers',
                      value: '${peerUniverse.excludedCompanyCount}',
                      detail: 'Removed before comparison generation.',
                      accent: AppTheme.terracotta,
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Verification mode',
                      value: peerUniverse.verificationEnabled
                          ? 'SEC'
                          : 'Manual',
                      detail: 'Current listing verification behavior.',
                      accent: AppTheme.amber,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Ranked peers',
          subtitle:
              'These companies currently score highest after peer filtering and product-level matching.',
          child: Wrap(
            spacing: 16,
            runSpacing: 16,
            children: peerUniverse.rankedCompanies.map((RankedPeer rankedPeer) {
              final peer = payload.eligiblePeerCompanyById(
                rankedPeer.peerCompanyId,
              );
              return SizedBox(
                width: 320,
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
                        peer?.name ?? rankedPeer.peerCompanyName,
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${peer?.ticker ?? ''} ${peer?.exchange ?? ''}'.trim(),
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 14),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: <Widget>[
                          PillTag(
                            label:
                                '${rankedPeer.matchedProductCount} matched products',
                            color: AppTheme.seafoam,
                          ),
                          PillTag(
                            label:
                                'rank ${rankedPeer.peerRankScore.toStringAsFixed(2)}',
                            color: AppTheme.amber,
                          ),
                          ConfidenceBadge(
                            label: 'avg confidence',
                            score: rankedPeer.averageConfidenceScore,
                          ),
                        ],
                      ),
                      if (peer != null) ...<Widget>[
                        const SizedBox(height: 14),
                        Text(
                          peer.description,
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                        const SizedBox(height: 12),
                        TagList(tags: peer.primaryMarketFocus),
                      ],
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Eligible peer profiles',
          subtitle:
              'This is the richer company catalog that the comparison app can drill into today.',
          child: Column(
            children: peerUniverse.eligibleCompanies.map((
              EligiblePeerCompany peer,
            ) {
              final productNames = peer.products
                  .map((PeerProductBrief product) => product.productName)
                  .toList();
              return Padding(
                padding: const EdgeInsets.only(bottom: 14),
                child: Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(color: AppTheme.border),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Wrap(
                        spacing: 10,
                        runSpacing: 10,
                        alignment: WrapAlignment.spaceBetween,
                        children: <Widget>[
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Text(
                                peer.name,
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                              const SizedBox(height: 6),
                              Text(
                                '${peer.ticker} • ${peer.exchange}',
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ],
                          ),
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: <Widget>[
                              PillTag(
                                label: '${peer.matchedProductCount} matched',
                                color: AppTheme.seafoam,
                              ),
                              if (peer.peerRankScore != null)
                                PillTag(
                                  label:
                                      'rank ${peer.peerRankScore!.toStringAsFixed(2)}',
                                  color: AppTheme.amber,
                                ),
                            ],
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Text(
                        peer.description,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 12),
                      TagList(tags: peer.primaryMarketFocus),
                      const SizedBox(height: 12),
                      TagList(tags: productNames, limit: 5),
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ),
        if (peerUniverse.excludedCompanies.isNotEmpty) ...<Widget>[
          const SizedBox(height: 18),
          DashboardSectionCard(
            title: 'Excluded peers',
            subtitle:
                'Keeping this list visible helps explain why private, acquired, or delisted entities do not stay in the app.',
            child: Column(
              children: peerUniverse.excludedCompanies.map((
                ExcludedPeerCompany peer,
              ) {
                return Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: AppTheme.terracotta.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Text(
                          '${peer.name} (${peer.ticker})',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: <Widget>[
                            PillTag(
                              label: peer.companyStatus,
                              color: AppTheme.terracotta,
                            ),
                            if (peer.exchange.isNotEmpty)
                              PillTag(
                                label: peer.exchange,
                                color: AppTheme.amber,
                              ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        BulletList(items: peer.exclusionReasons),
                      ],
                    ),
                  ),
                );
              }).toList(),
            ),
          ),
        ],
      ],
    );
  }
}
