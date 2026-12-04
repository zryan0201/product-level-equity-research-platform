import 'dart:convert';

import 'package:flutter/services.dart';

import '../models/dashboard_payload.dart';

abstract class DashboardRepository {
  const DashboardRepository();

  Future<DashboardPayload> load();
}

class AssetDashboardRepository extends DashboardRepository {
  const AssetDashboardRepository({
    this.assetPath = 'assets/data/app_dashboard_payload.json',
  });

  final String assetPath;

  @override
  Future<DashboardPayload> load() async {
    final rawJson = await rootBundle.loadString(assetPath);
    final decoded = jsonDecode(rawJson);
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException('Dashboard payload must be a JSON object.');
    }
    return DashboardPayload.fromJson(decoded);
  }
}
