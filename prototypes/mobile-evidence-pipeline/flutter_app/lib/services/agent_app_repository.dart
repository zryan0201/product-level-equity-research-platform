import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

import '../models/mobile_agent_app_state.dart';

abstract class AgentAppRepository {
  const AgentAppRepository();

  Future<MobileAgentAppState> load();

  Future<AgentJobRecord> createJob(String companyQuery);

  bool get isApiBacked => false;
}

class AssetAgentAppRepository extends AgentAppRepository {
  const AssetAgentAppRepository({
    this.assetPath = 'assets/data/mobile_agent_app_state.json',
  });

  final String assetPath;

  @override
  Future<MobileAgentAppState> load() async {
    final rawJson = await rootBundle.loadString(assetPath);
    final decoded = jsonDecode(rawJson);
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException(
        'Mobile agent app state must be a JSON object.',
      );
    }
    return MobileAgentAppState.fromJson(decoded);
  }

  @override
  Future<AgentJobRecord> createJob(String companyQuery) async {
    return AgentJobRecord.queued(companyQuery);
  }
}

class ApiAgentAppRepository extends AgentAppRepository {
  ApiAgentAppRepository({
    required String baseUrl,
    AssetAgentAppRepository? fallbackRepository,
  }) : baseUri = Uri.parse(_normalizeBaseUrl(baseUrl)),
       fallbackRepository =
           fallbackRepository ?? const AssetAgentAppRepository();

  final Uri baseUri;
  final AssetAgentAppRepository fallbackRepository;

  @override
  bool get isApiBacked => true;

  @override
  Future<MobileAgentAppState> load() async {
    try {
      final payload = await _requestJson('GET', '/api/mobile/app-state');
      final state = payload['state'];
      if (state is! Map<String, dynamic>) {
        throw const FormatException(
          'API app-state response is missing `state`.',
        );
      }
      return MobileAgentAppState.fromJson(state);
    } catch (_) {
      return fallbackRepository.load();
    }
  }

  @override
  Future<AgentJobRecord> createJob(String companyQuery) async {
    try {
      final payload = await _requestJson(
        'POST',
        '/api/mobile/jobs',
        body: <String, dynamic>{'company_query': companyQuery},
      );
      final job = payload['job'];
      if (job is! Map<String, dynamic>) {
        throw const FormatException(
          'API job-create response is missing `job`.',
        );
      }
      return AgentJobRecord.fromJson(job);
    } catch (_) {
      return fallbackRepository.createJob(companyQuery);
    }
  }

  Future<Map<String, dynamic>> _requestJson(
    String method,
    String path, {
    Map<String, dynamic>? body,
  }) async {
    final client = HttpClient();
    try {
      final request = await client.openUrl(method, baseUri.resolve(path));
      request.headers.set(HttpHeaders.acceptHeader, 'application/json');
      if (body != null) {
        request.headers.set(HttpHeaders.contentTypeHeader, 'application/json');
        request.write(jsonEncode(body));
      }
      final response = await request.close();
      final responseText = await utf8.decoder.bind(response).join();
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw HttpException(
          'API request failed with ${response.statusCode}: $responseText',
          uri: baseUri.resolve(path),
        );
      }
      final decoded = jsonDecode(responseText);
      if (decoded is! Map<String, dynamic>) {
        throw const FormatException('API response must be a JSON object.');
      }
      return decoded;
    } finally {
      client.close(force: true);
    }
  }
}

AgentAppRepository createDefaultAgentAppRepository() {
  const baseUrl = String.fromEnvironment('FULL_PIPELINE_API_BASE_URL');
  if (baseUrl.trim().isEmpty) {
    return const AssetAgentAppRepository();
  }
  return ApiAgentAppRepository(baseUrl: baseUrl);
}

String _normalizeBaseUrl(String value) {
  final trimmed = value.trim();
  if (trimmed.endsWith('/')) {
    return trimmed.substring(0, trimmed.length - 1);
  }
  return trimmed;
}
